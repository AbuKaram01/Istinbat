# SPDX-FileCopyrightText: 2026 AbuKaram01
# SPDX-License-Identifier: AGPL-3.0-or-later

"""State shared by the whole interface: settings, storage, translations, worker and engine."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from ..core.catalog import ModelOption
from ..core.engine import Engine
from ..core.indexer import IndexReport, index_library, indexed_book_names, rebuild_library, remove_book
from ..core.progress import CancelCheck, ProgressCallback
from ..core.settings import Language, Settings, load_settings, save_settings
from ..i18n import Translator
from ..storage import ConversationStore
from .downloads import Downloader, DownloadManager
from .worker import Dispatch, Task, Worker

EngineFactory = Callable[[Settings, ProgressCallback | None], Engine]
# Indexing without a loaded engine: (settings, progress=..., cancel=...) -> report.
LibraryJob = Callable[..., IndexReport]


class AppServices:
    """Owns everything windows share, so a window can be rebuilt without losing state.

    The language switch rebuilds the window (right-to-left layout only applies to
    newly created widgets); the engine, storage and worker survive it.
    """

    def __init__(
        self,
        settings: Settings,
        worker: Worker,
        *,
        settings_path: str | Path | None = None,
        store: ConversationStore | None = None,
        engine_factory: EngineFactory = Engine.load,
        downloader: Downloader | None = None,
        indexer: LibraryJob = index_library,
        rebuilder: LibraryJob = rebuild_library,
    ) -> None:
        self.settings = settings
        self.worker = worker
        self.store = store or ConversationStore(settings.paths.conversations_db)
        self.translate = Translator(settings.app.language)
        self.engine: Engine | None = None
        self.load_error: Exception | None = None
        self.loading = False
        self._settings_path = settings_path
        self._engine_factory = engine_factory
        self._indexer = indexer
        self._rebuilder = rebuilder
        extra = {} if downloader is None else {"downloader": downloader}
        self.downloads = DownloadManager(
            settings, lambda callback: worker.post(callback), on_installed=self._use_downloaded_model, **extra,
        )

    @classmethod
    def create_default(cls, dispatch: Dispatch) -> AppServices:
        """Build the services from the user's saved settings."""
        return cls(load_settings(), Worker(dispatch))

    # -- Settings ---------------------------------------------------------------

    def save_settings(self) -> None:
        save_settings(self.settings, self._settings_path)

    def _use_downloaded_model(self, option: ModelOption, path: Path) -> None:
        """Point the settings at a model the user has just downloaded."""
        self.use_model(option, path)

    def use_model(self, option: ModelOption, path: Path | None = None) -> None:
        """Select a downloaded model; it takes effect the next time the models are loaded."""
        chosen = path or option.local_path(self.settings.paths.models_dir)
        setattr(self.settings.paths, option.kind.settings_attribute, str(chosen))
        self.save_settings()

    def should_show_welcome(self) -> bool:
        """Return whether the first-run guide should open at start-up.

        Only someone who has not seen it and has no models does. An existing installation (all three models
        present) never sees it and is recorded as done, so deleting a model later does not bring it up either.
        """
        if self.settings.app.welcome_done:
            return False
        if self.settings.paths.models_ready():
            self.mark_welcome_done()
            return False
        return True

    def mark_welcome_done(self) -> None:
        """Record that the guide has been dealt with."""
        if not self.settings.app.welcome_done:
            self.settings.app.welcome_done = True
            self.save_settings()

    def set_sidebar_open(self, is_open: bool) -> None:
        """Remember whether the person left the conversation sidebar open, for the next start."""
        if self.settings.app.sidebar_open != is_open:
            self.settings.app.sidebar_open = is_open
            self.save_settings()

    def indexed_books(self) -> list[str]:
        """Names of the indexed books, known without loading the engine."""
        return indexed_book_names(self.settings)

    def remove_book(self, path: str) -> bool:
        """Take a book out of the index; False if it was not indexed.

        With the engine loaded the search index follows at once. Without it the vector store is opened on its own,
        which needs no model, and the engine builds its search index from the store when it loads.
        """
        if self.engine is not None:
            return self.engine.remove_book(path)
        return remove_book(self.settings, path)

    def index_library(self, progress: ProgressCallback | None = None, cancel: CancelCheck | None = None) -> IndexReport:
        """Index new and modified books, and drop the removed ones.

        With the engine loaded its embedder is used and the search index follows at once. Without it nothing is
        loaded up front: the vector store opens on its own and the embedding model is loaded only if some book
        has text to index (so a library with nothing new costs no memory at all), then released. The engine builds
        its search index from the store when it loads.
        """
        if self.engine is not None:
            return self.engine.index_library(progress, cancel)
        return self._indexer(self.settings, progress=progress, cancel=cancel)

    def rebuild_index(self, progress: ProgressCallback | None = None, cancel: CancelCheck | None = None) -> IndexReport:
        """Wipe the index and index every book again, loading models in the same way as :meth:`index_library`."""
        if self.engine is not None:
            return self.engine.rebuild_index(progress, cancel)
        return self._rebuilder(self.settings, progress=progress, cancel=cancel)

    def set_language(self, language: Language) -> None:
        self.settings.app.language = language
        self.translate.set_language(language)
        self.save_settings()

    # -- Engine -----------------------------------------------------------------

    def load_engine(
        self,
        on_progress: Callable[..., None] | None = None,
        on_done: Callable[[], None] | None = None,
        on_error: Callable[[Exception], None] | None = None,
    ) -> Task:
        """Load the engine in the background; callbacks run on the interface thread."""
        self.engine, self.load_error, self.loading = None, None, True

        def job(_task: Task) -> Engine:
            report = (lambda progress: self.worker.post(on_progress, progress)) if on_progress else None
            return self._engine_factory(self.settings, report)

        def loaded(engine: Engine) -> None:
            self.engine, self.loading = engine, False
            if on_done:
                on_done()

        def failed(error: Exception) -> None:
            self.load_error, self.loading = error, False
            if on_error:
                on_error(error)

        return self.worker.submit(job, on_done=loaded, on_error=failed)

    def unload_engine(self) -> None:
        self.engine = None

    def clear_load_error(self) -> None:
        """Forget a failed load, so that a rebuilt window opens on the main page again."""
        self.load_error = None
