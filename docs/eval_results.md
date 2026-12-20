# Extractor Evaluation Results

Dataset: `tests/data/extraction_eval.jsonl` (40 sentences, including 5 mixed English/Roman Urdu).

| Field | rule-based |
| --- | --- |
| type | 35/38 (92.1%) |
| location_name | 37/37 (100.0%) |
| injured | 13/14 (92.9%) |
| floors | 4/4 (100.0%) |
| building | 14/14 (100.0%) |
| condition | 8/8 (100.0%) |
| severity | 6/6 (100.0%) |
| armed | 6/6 (100.0%) |
| hazmat | 5/5 (100.0%) |
| trapped | 4/4 (100.0%) |
| **Exact match** | **37/40 (92.5%)** |
| Retries | 0 |
| Fallbacks | 0 |

## Misses — rule-based (3)

- #32: 'Big fier on 3rd floor in G-11 home'
- #33: 'Accidnt near D-12, 2 ppl injurd'
- #35: 'Man having difficulty breathing at H-9'
