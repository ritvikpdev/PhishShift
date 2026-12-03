# Step 8: signals on slices and references

Benign data: **final** (source `panel`, 9 of 26 crawls). Provisional numbers are not findings.

Signal table: 822 rows (week x slice x reference); weeks per background: {'chronological': 99, 'stationary': 38}. Medians over reference and monitored weeks:

| background | slice | reference | phase | s1 | s2 | s3 | s4 | d1 | e1 | b1 | b2 | b3 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| chronological | novel | anchor | monitored | 0.6983 | 0.0187 | 0.9595 | 0.0276 | 0.0573 | 0.7759 |  |  |  |
| chronological | novel | anchor | reference | 0.4987 | 0.0367 | 0.9602 | 0.0243 | 0.0300 | 0.8287 |  |  |  |
| chronological | novel | recent | monitored | 0.4980 | 0.0187 | 0.8788 | 0.0276 | 0.0237 | 0.7759 |  |  |  |
| chronological | novel | recent | reference | 0.4662 | 0.0367 | 0.8692 | 0.0243 | 0.0249 | 0.8287 |  |  |  |
| chronological | risky | anchor | monitored | 0.5907 | 0.0031 | 0.9096 | 0.0374 | 0.0409 | 0.7759 |  |  |  |
| chronological | risky | anchor | reference | 0.4537 | 0.0011 | 0.9046 | 0.0448 | 0.0196 | 0.8287 |  |  |  |
| chronological | risky | recent | monitored | 0.4134 | 0.0031 | 0.7867 | 0.0374 | 0.0173 | 0.7759 |  |  |  |
| chronological | risky | recent | reference | 0.4561 | 0.0011 | 0.7838 | 0.0448 | 0.0158 | 0.8287 |  |  |  |
| chronological | whole | anchor | monitored | 0.1591 | 0.0089 | 0.8776 |  | 0.0027 | 0.7759 | 0.0349 | 0.0133 | 0.0024 |
| chronological | whole | anchor | reference | 0.1169 | 0.0085 | 0.8704 |  | 0.0008 | 0.8287 | 0.0403 | 0.0061 | 0.0009 |
| chronological | whole | recent | monitored | 0.1040 | 0.0089 | 0.8649 |  | 0.0006 | 0.7759 |  |  |  |
| chronological | whole | recent | reference | 0.1083 | 0.0085 | 0.8677 |  | 0.0006 | 0.8287 |  |  |  |
| stationary | novel | anchor | monitored | 0.4679 | 0.0000 | 0.9609 | 0.0212 | 0.0093 | 0.6390 |  |  |  |
| stationary | novel | anchor | reference | 0.4686 | 0.0000 | 0.9610 | 0.0204 | 0.0087 | 0.6421 |  |  |  |
| stationary | novel | recent | monitored | 0.5204 | 0.0000 | 0.8848 | 0.0212 | 0.0096 | 0.6390 |  |  |  |
| stationary | novel | recent | reference | 0.5176 | 0.0000 | 0.8918 | 0.0204 | 0.0104 | 0.6421 |  |  |  |
| stationary | risky | anchor | monitored | 0.3418 | 0.0000 | 0.8930 | 0.0498 | 0.0037 | 0.6390 |  |  |  |
| stationary | risky | anchor | reference | 0.3422 | 0.0000 | 0.8925 | 0.0503 | 0.0032 | 0.6421 |  |  |  |
| stationary | risky | recent | monitored | 0.3760 | 0.0000 | 0.7927 | 0.0498 | 0.0040 | 0.6390 |  |  |  |
| stationary | risky | recent | reference | 0.3707 | 0.0000 | 0.7897 | 0.0503 | 0.0041 | 0.6421 |  |  |  |
| stationary | whole | anchor | monitored | 0.0671 | 0.0000 | 0.8703 |  | 0.0002 | 0.6390 | 0.0645 | 0.0013 | 0.0002 |
| stationary | whole | anchor | reference | 0.0671 | 0.0000 | 0.8701 |  | 0.0002 | 0.6421 | 0.0625 | 0.0012 | 0.0001 |
| stationary | whole | recent | monitored | 0.0759 | 0.0000 | 0.8696 |  | 0.0002 | 0.6390 |  |  |  |
| stationary | whole | recent | reference | 0.0751 | 0.0000 | 0.8694 |  | 0.0002 | 0.6421 |  |  |  |

S4 is undefined for the whole stream; B1-B3 are whole-stream, anchor-only baselines; E1 is whole-stream. Signals read only url_key, url and the week (tests/test_signals.py).
