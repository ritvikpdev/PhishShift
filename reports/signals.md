# Step 8: signals on slices and references

Benign data: **provisional** (source `feasibility`, 2 of 26 crawls). Provisional numbers are not findings.

Signal table: 822 rows (week x slice x reference); weeks per background: {'chronological': 99, 'stationary': 38}. Medians over reference and monitored weeks:

| background | slice | reference | phase | s1 | s2 | s3 | s4 | d1 | e1 | b1 | b2 | b3 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| chronological | novel | anchor | monitored | 0.8418 | 0.0000 | 0.9610 | 0.0416 | 0.5641 | 0.9942 |  |  |  |
| chronological | novel | anchor | reference | 0.8266 | 0.0000 | 0.9623 | 0.0330 | 0.4978 | 0.9944 |  |  |  |
| chronological | novel | recent | monitored | 0.7188 | 0.0000 | 0.8723 | 0.0416 | 0.3975 | 0.9942 |  |  |  |
| chronological | novel | recent | reference | 0.7889 | 0.0000 | 0.9273 | 0.0330 | 0.4381 | 0.9944 |  |  |  |
| chronological | risky | anchor | monitored | 0.6057 | 0.0000 | 0.9230 | 0.0534 | 0.2187 | 0.9942 |  |  |  |
| chronological | risky | anchor | reference | 0.5608 | 0.0000 | 0.9232 | 0.0600 | 0.1793 | 0.9944 |  |  |  |
| chronological | risky | recent | monitored | 0.5158 | 0.0000 | 0.8098 | 0.0534 | 0.1842 | 0.9942 |  |  |  |
| chronological | risky | recent | reference | 0.5252 | 0.0000 | 0.7968 | 0.0600 | 0.1508 | 0.9944 |  |  |  |
| chronological | whole | anchor | monitored | 0.0625 | 0.0000 | 0.7167 |  | 0.0019 | 0.9942 | 0.1531 | 0.0100 | 0.0017 |
| chronological | whole | anchor | reference | 0.0598 | 0.0000 | 0.7163 |  | 0.0019 | 0.9944 | 0.1499 | 0.0115 | 0.0017 |
| chronological | whole | recent | monitored | 0.0280 | 0.0000 | 0.7085 |  | 0.0007 | 0.9942 |  |  |  |
| chronological | whole | recent | reference | 0.0281 | 0.0000 | 0.7084 |  | 0.0005 | 0.9944 |  |  |  |
| stationary | novel | anchor | monitored | 0.7394 | 0.1202 | 0.9666 | 0.0246 | 0.1213 | 0.9051 |  |  |  |
| stationary | novel | anchor | reference | 0.7396 | 0.1405 | 0.9669 | 0.0236 | 0.1685 | 0.9042 |  |  |  |
| stationary | novel | recent | monitored | 0.7381 | 0.1202 | 0.9194 | 0.0246 | 0.1234 | 0.9051 |  |  |  |
| stationary | novel | recent | reference | 0.7286 | 0.1405 | 0.9171 | 0.0236 | 0.1780 | 0.9042 |  |  |  |
| stationary | risky | anchor | monitored | 0.5355 | 0.1004 | 0.9160 | 0.0490 | 0.0539 | 0.9051 |  |  |  |
| stationary | risky | anchor | reference | 0.5255 | 0.1044 | 0.9157 | 0.0484 | 0.0452 | 0.9042 |  |  |  |
| stationary | risky | recent | monitored | 0.5431 | 0.1004 | 0.7977 | 0.0490 | 0.0575 | 0.9051 |  |  |  |
| stationary | risky | recent | reference | 0.5262 | 0.1044 | 0.7887 | 0.0484 | 0.0490 | 0.9042 |  |  |  |
| stationary | whole | anchor | monitored | 0.0260 | 0.0925 | 0.7242 |  | 0.0001 | 0.9051 | 0.2232 | 0.0004 | 0.0002 |
| stationary | whole | anchor | reference | 0.0256 | 0.0943 | 0.7242 |  | 0.0001 | 0.9042 | 0.2236 | 0.0011 | 0.0001 |
| stationary | whole | recent | monitored | 0.0260 | 0.0925 | 0.7233 |  | 0.0001 | 0.9051 |  |  |  |
| stationary | whole | recent | reference | 0.0252 | 0.0943 | 0.7233 |  | 0.0001 | 0.9042 |  |  |  |

S4 is undefined for the whole stream; B1-B3 are whole-stream, anchor-only baselines; E1 is whole-stream. Signals read only url_key, url and the week (tests/test_signals.py).
