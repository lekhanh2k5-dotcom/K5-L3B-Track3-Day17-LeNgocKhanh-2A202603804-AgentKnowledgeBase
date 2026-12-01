# Benchmark results

25 questions · generator = MODEL_STRONG (`deepseek/deepseek-v4.1-flash-1017`) · judge = same model, judge cost excluded

prices (USD per 1M tokens in / out, as recorded per row): strong 0.02 / 0.2 · fast 0.02 / 0.2

| system | accuracy | gold-page recall | latency (s) | LLM calls | tokens in / out | cost / q (USD) | errors |
|---|---|---|---|---|---|---|---|
| closed_book | 44% | 0% | 7.45 | 1.0 | 67 / 1073 | 0.0002 | 0 |
| flat | 94% | 93% | 2.62 | 1.0 | 1052 / 218 | 0.0001 | 0 |
| agentic | 96% | 92% | 5.91 | 2.5 | 2668 / 476 | 0.0001 | 0 |
| wiki | 52% | 71% | 2.03 | 1.0 | 2405 / 162 | 0.0001 | 0 |
| graph | 84% | 82% | 2.31 | 1.0 | 2769 / 208 | 0.0001 | 0 |
| hybrid | 90% | 98% | 2.59 | 1.0 | 2945 / 243 | 0.0001 | 0 |

## Accuracy by question type

| type | closed_book | flat | agentic | wiki | graph | hybrid |
|---|---|---|---|---|---|---|
| aggregation (n=2) | 50% | 75% | 100% | 25% | 100% | 75% |
| conflict (n=1) | 50% | 50% | 50% | 100% | 50% | 50% |
| cross_component (n=3) | 33% | 100% | 100% | 67% | 67% | 100% |
| multi_hop (n=4) | 62% | 88% | 88% | 25% | 62% | 75% |
| single_hop (n=13) | 42% | 100% | 100% | 50% | 92% | 96% |
| unanswerable (n=2) | 25% | 100% | 100% | 100% | 100% | 100% |

## One-off indexing cost

| index | LLM calls | tokens in / out | LLM time (s) | cost (USD) |
|---|---|---|---|---|
| wiki | 132 | 214962 / 213080 | 1108.6 | 0.0469 |
| graph | 110 | 120170 / 335024 | 1683.5 | 0.0694 |

## Per-question scores

| id | type | closed_book | flat | agentic | wiki | graph | hybrid |
|---|---|---|---|---|---|---|---|
| q01 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q02 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q03 | single_hop | 0.5 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q04 | single_hop | 0.5 | 1.0 | 1.0 | 0.0 | 0.5 | 1.0 |
| q05 | single_hop | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q06 | multi_hop | 1.0 | 1.0 | 1.0 | 0.5 | 1.0 | 1.0 |
| q07 | aggregation | 0.5 | 0.5 | 1.0 | 0.5 | 1.0 | 0.5 |
| q08 | single_hop | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q09 | cross_component | 0.0 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q10 | cross_component | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q11 | conflict | 0.5 | 0.5 | 0.5 | 1.0 | 0.5 | 0.5 |
| q12 | single_hop | 0.5 | 1.0 | 1.0 | 0.5 | 1.0 | 1.0 |
| q13 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q14 | cross_component | 0.0 | 1.0 | 1.0 | 1.0 | 0.0 | 1.0 |
| q15 | single_hop | 0.5 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q16 | single_hop | 0.5 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q17 | multi_hop | 0.5 | 1.0 | 1.0 | 0.0 | 0.0 | 0.5 |
| q18 | multi_hop | 0.5 | 0.5 | 0.5 | 0.0 | 0.5 | 0.5 |
| q19 | single_hop | 0.5 | 1.0 | 1.0 | 0.0 | 0.5 | 0.5 |
| q20 | single_hop | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q21 | aggregation | 0.5 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q22 | single_hop | 0.5 | 1.0 | 1.0 | 0.0 | 1.0 | 1.0 |
| q23 | multi_hop | 0.5 | 1.0 | 1.0 | 0.5 | 1.0 | 1.0 |
| q24 | unanswerable | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| q25 | unanswerable | 0.5 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |

Prices come from PRICE_* in .env at run time (placeholders unless you set them); indexing cost is priced when the index is built. Latency = max(wall time, recorded LLM time): cache hits replay the original call latency.
