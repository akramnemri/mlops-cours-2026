# Benchmark de latence — german-credit, modèle v10

1000 appels par backend, après 10 appels de chauffe · x86_64 · Python 3.12.15

| Backend | P50 (ms) | P95 (ms) | P99 (ms) |
|---|---|---|---|
| sklearn_pipeline | 4.282 | 7.303 | 9.367 |
| onnx_python | 0.083 | 0.197 | 0.332 |
| onnx_batch_100 | 0.363 | 0.644 | 1.237 |

Accélération ONNX vs scikit-learn (P50, 1 ligne) : x51.7
