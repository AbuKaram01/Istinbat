# Third-Party Notices

Istinbat is licensed under AGPL-3.0-or-later ([LICENSE](../LICENSE)).
It builds on the components below. Each license text in this folder is
the upstream file, unmodified.

- **Linux installers and packages** create a private environment and
  download the Python libraries at install time.
- **The Windows installer** bundles the Python libraries, Python 3.14,
  the GTK 4 and libadwaita runtime and the Visual C++ runtime.
- **Models** are downloaded by the application on demand and are not
  distributed with it.

## Direct dependencies

| Component | Version | License | Text | Role |
|-----------|---------|---------|------|------|
| chromadb | 1.5.9 | Apache-2.0 | [text](chromadb.txt) | Vector store |
| markdown-it-py | 4.4.0 | MIT | [license](markdown-it-py.txt), [markdown-it](markdown-it-py-markdown-it.txt) | Answer rendering |
| NumPy | 2.5.5 | BSD-3-Clause and others | [text](numpy.txt) | Numerics |
| rank-bm25 | 0.2.2 | Apache-2.0 | [text](rank-bm25.txt) | Keyword search |
| sentence-transformers | 6.3.0 | Apache-2.0 | [license](sentence-transformers.txt), [NOTICE](sentence-transformers-NOTICE.txt) | Embedding and reranking |
| llama-cpp-python | 0.3.38 | MIT | [text](llama-cpp-python.txt) | Language model binding |
| PyMuPDF | 1.28.2 | AGPL-3.0 (dual-licensed) | [text](pymupdf.txt) | Reading PDF files; includes the MuPDF library |
| PyGObject | — | LGPL-2.1-or-later | [text](pygobject.txt) | GTK bindings |

## Transitive dependencies

| Component | Version | License | Text |
|-----------|---------|---------|------|
| aiohappyeyeballs | 2.7.1 | PSF-2.0 | [text](aiohappyeyeballs.txt) |
| aiohttp | 3.14.5 | Apache-2.0 AND MIT | [text](aiohttp.txt) |
| aiohttp-retry | 2.9.1 | MIT | [text](aiohttp-retry.txt) |
| aiosignal | 1.4.0 | Apache-2.0 | [text](aiosignal.txt) |
| annotated-doc | 0.0.7 | MIT | [text](annotated-doc.txt) |
| annotated-types | 0.8.0 | MIT | [text](annotated-types.txt) |
| anyio | 4.16.0 | MIT | [text](anyio.txt) |
| attrs | 26.1.0 | MIT | [text](attrs.txt) |
| bcrypt | 5.1.0 | Apache-2.0 | [text](bcrypt.txt) |
| build | 1.6.1 | MIT | [text](build.txt) |
| certifi | 2026.11.20 | MPL-2.0 | [text](certifi.txt) |
| charset-normalizer | 3.5.3 | MIT | [text](charset-normalizer.txt) |
| click | 8.5.1 | BSD-3-Clause | [text](click.txt) |
| cloudpickle | 3.1.3 | BSD-3-Clause | [text](cloudpickle.txt) |
| durationpy | 0.12 | MIT | [text](durationpy.txt) |
| filelock | 4.7.0 | MIT | [text](filelock.txt) |
| FlatBuffers | 26.12.11 | Apache-2.0 | [text](flatbuffers.txt) |
| frozenlist | 1.8.0 | Apache-2.0 | [text](frozenlist.txt) |
| fsspec | 2026.9.0 | BSD-3-Clause | [text](fsspec.txt) |
| googleapis-common-protos | 1.76.0 | Apache-2.0 | [text](googleapis-common-protos.txt) |
| grpcio | 1.86.1 | Apache-2.0 | [text](grpcio.txt) |
| h11 | 0.16.0 | MIT | [text](h11.txt) |
| hf-xet | 1.8.2 | Apache-2.0 | [text](hf-xet.txt) |
| httpcore | 1.0.9 | BSD-3-Clause | [text](httpcore.txt) |
| httpcore2 | 2.18.2 | BSD-3-Clause | [text](httpcore2.txt) |
| httptools | 0.9.0 | MIT | [text](httptools.txt) |
| httpx | 0.29.0 | BSD-3-Clause | [text](httpx.txt) |
| httpx2 | 2.18.2 | BSD-3-Clause | [text](httpx2.txt) |
| huggingface_hub | 2.8.0 | Apache-2.0 | [text](huggingface-hub.txt) |
| idna | 3.22 | BSD-3-Clause | [text](idna.txt) |
| importlib_resources | 7.1.0 | Apache-2.0 | [text](importlib-resources.txt) |
| Jinja2 | 3.1.6 | BSD-3-Clause | [text](jinja2.txt) |
| joblib | 1.6.0 | BSD-3-Clause | [text](joblib.txt) |
| jsonschema | 4.26.0 | MIT | [text](jsonschema.txt) |
| jsonschema-specifications | 2025.9.1 | MIT | [text](jsonschema-specifications.txt) |
| kernels | 0.19.3 | Apache-2.0 | [text](kernels.txt) |
| kubernetes | 37.0.3 | Apache-2.0 | [text](kubernetes.txt) |
| MarkupSafe | 3.0.4 | BSD-3-Clause | [text](markupsafe.txt) |
| mdurl | 0.1.2 | MIT | [text](mdurl.txt) |
| mmh3 | 5.3.2 | MIT | [text](mmh3.txt) |
| mpmath | 1.3.0 | BSD-3-Clause | [text](mpmath.txt) |
| multidict | 7.3.0 | Apache-2.0 | [text](multidict.txt) |
| narwhals | 2.31.0 | MIT | [text](narwhals.txt) |
| networkx | 3.7 | BSD-3-Clause | [text](networkx.txt) |
| oauthlib | 4.0.1 | BSD-3-Clause | [text](oauthlib.txt) |
| ONNX Runtime | 1.32.0 | MIT | [text](onnxruntime.txt) |
| opentelemetry-api | 1.46.2 | Apache-2.0 | [text](opentelemetry-api.txt) |
| opentelemetry-exporter-otlp-common | 0.67b2 | Apache-2.0 | [text](opentelemetry-exporter-otlp-common.txt) |
| opentelemetry-exporter-otlp-proto-common | 1.46.2 | Apache-2.0 | [text](opentelemetry-exporter-otlp-proto-common.txt) |
| opentelemetry-exporter-otlp-proto-grpc | 1.46.2 | Apache-2.0 | [text](opentelemetry-exporter-otlp-proto-grpc.txt) |
| opentelemetry-proto | 1.46.2 | Apache-2.0 | [text](opentelemetry-proto.txt) |
| opentelemetry-sdk | 1.46.2 | Apache-2.0 | [text](opentelemetry-sdk.txt) |
| opentelemetry-semantic-conventions | 0.67b2 | Apache-2.0 | [text](opentelemetry-semantic-conventions.txt) |
| orjson | 3.13.0 | MPL-2.0 AND (Apache-2.0 OR MIT) | [Apache-2.0](orjson-APACHE.txt), [MIT](orjson-MIT.txt), [MPL-2.0](orjson-MPL-2.0.txt) |
| overrides | 7.7.0 | Apache-2.0 | [text](overrides.txt) |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | [Apache-2.0](packaging-APACHE.txt), [BSD](packaging-BSD.txt) |
| propcache | 0.5.4 | Apache-2.0 | [license](propcache.txt), [NOTICE](propcache-NOTICE.txt) |
| protobuf | 7.37.1 | BSD-3-Clause | [text](protobuf.txt) |
| pybase64 | 1.5.4 | BSD-2-Clause | [text](pybase64.txt) |
| pydantic | 2.14.4 | MIT | [text](pydantic.txt) |
| pydantic-settings | 2.16.4 | MIT | [text](pydantic-settings.txt) |
| pydantic_core | 2.50.5 | MIT | [text](pydantic-core.txt) |
| Pygments | 2.21.1 | BSD-2-Clause | [text](pygments.txt) |
| PyPika | 0.51.1 | Apache-2.0 | [text](pypika.txt) |
| pyproject_hooks | 1.3.3 | MIT | [text](pyproject-hooks.txt) |
| python-dateutil | 4.0.0 | BSD-3-Clause | [text](python-dateutil.txt) |
| python-dotenv | 1.2.4 | BSD-3-Clause | [text](python-dotenv.txt) |
| PyTorch | 2.16.0 | BSD-3-Clause | [text](torch.txt) |
| PyYAML | 6.0.5 | MIT | [text](pyyaml.txt) |
| referencing | 0.37.0 | MIT | [text](referencing.txt) |
| regex | 2026.12.23 | Apache-2.0 AND CNRI-Python | [text](regex.txt) |
| requests | 2.34.2 | Apache-2.0 | [license](requests.txt), [NOTICE](requests-NOTICE.txt) |
| requests-oauthlib | 2.0.0 | ISC | [text](requests-oauthlib.txt) |
| rich | 15.0.0 | MIT | [text](rich.txt) |
| rpds-py | 2026.12.2 | MIT | [text](rpds-py.txt) |
| safetensors | 0.8.0 | Apache-2.0 | [text](safetensors.txt) |
| scikit-learn | 1.10.0 | BSD-3-Clause | [text](scikit-learn.txt) |
| SciPy | 1.18.1 | BSD-3-Clause | [text](scipy.txt) |
| setuptools | 84.2.1 | MIT | [text](setuptools.txt) |
| shellingham | 1.5.4 | ISC | [text](shellingham.txt) |
| sympy | 1.14.0 | BSD-3-Clause | [text](sympy.txt) |
| tenacity | 9.2.1 | Apache-2.0 | [text](tenacity.txt) |
| threadpoolctl | 3.8.0 | BSD-3-Clause | [text](threadpoolctl.txt) |
| tokenizers | 0.23.3 | Apache-2.0 | [text](tokenizers.txt) |
| tomlkit | 0.15.3 | MIT | [text](tomlkit.txt) |
| tqdm | 4.70.2 | MPL-2.0 AND MIT | [text](tqdm.txt) |
| transformers | 5.27.1 | Apache-2.0 | [text](transformers.txt) |
| truststore | 0.10.5 | MIT | [text](truststore.txt) |
| typer | 0.29.5 | MIT | [text](typer.txt) |
| typing-inspection | 0.4.5 | MIT | [text](typing-inspection.txt) |
| typing_extensions | 4.16.0 | PSF-2.0 | [text](typing-extensions.txt) |
| tzdata | 2026.6 | Apache-2.0 | [license](tzdata.txt), [Apache-2.0](tzdata-APACHE.txt) |
| urllib3 | 2.8.1 | MIT | [text](urllib3.txt) |
| uvicorn | 0.58.0 | BSD-3-Clause | [text](uvicorn.txt) |
| uvloop | 0.24.0 | MIT OR Apache-2.0 | [Apache-2.0](uvloop-APACHE.txt), [MIT](uvloop-MIT.txt) |
| watchfiles | 1.3.0 | MIT | [text](watchfiles.txt) |
| websocket-client | 1.9.2 | Apache-2.0 | [text](websocket-client.txt) |
| websockets | 17.4 | BSD-3-Clause | [text](websockets.txt) |
| yarl | 1.25.1 | Apache-2.0 | [license](yarl.txt), [NOTICE](yarl-NOTICE.txt) |

Versions are those resolved on 2026-12-25; `pyproject.toml` sets no
bounds.

## Native and system components

| Component | License | Text | Role |
|-----------|---------|------|------|
| llama.cpp | MIT | [llama.cpp.txt](llama.cpp.txt) | Inference engine, compiled into llama-cpp-python |
| GTK 4 | LGPL-2.0-or-later | [gtk.txt](gtk.txt) | Interface toolkit |
| libadwaita | LGPL-2.1-or-later | [libadwaita.txt](libadwaita.txt) | Interface components |
| Python | PSF-2.0 | [python.txt](python.txt) | Interpreter |
| Visual C++ Runtime | Microsoft redistributable terms | — | Windows installer only |
| Triton | MIT | [triton.txt](triton.txt) | CUDA builds of PyTorch only |
| NVIDIA CUDA libraries | NVIDIA proprietary | — | CUDA builds only; installed from PyPI, license inside each wheel |

GTK 4 and libadwaita come from the system on Linux and from a
[gvsbuild](https://github.com/wingtk/gvsbuild) runtime on Windows.

## Models (downloaded at runtime)

| Component | License | Source |
|-----------|---------|--------|
| BGE-M3 | MIT ([bge.txt](bge.txt)) | `BAAI/bge-m3` |
| BGE Reranker v2 M3 | [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0) | `BAAI/bge-reranker-v2-m3` |
| Gemma 4 (E2B, E4B), GGUF | [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0) | `unsloth/gemma-4-E2B-it-GGUF`, `unsloth/gemma-4-E4B-it-GGUF` |

## Notes

- PyTorch is listed at the version PyPI resolves. CPU builds come from
  PyTorch's own index and carry the same license.
- `bge.txt` is the license of BAAI's FlagEmbedding project, which the
  BGE-M3 model card states as MIT.
- Binary wheels can carry further native libraries. ONNX Runtime ships
  its own `ThirdPartyNotices.txt`; NumPy's and SciPy's license files
  include the notices of their bundled code.
- Development tools (pytest) are not distributed and are not listed.
