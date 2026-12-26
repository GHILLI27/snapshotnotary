# Studio results (v3, whole-paragraph rule) - 26 Dec 2026

- Demo contract (demo_mode true): 0x02215c805f76760E6010A30a58e4Da1177FBd147
- Live contract (demo_mode false): 0xcc7A6a9769FE317f5D1d344Ca13e31E8D6a3076e

All four tests below were run on the demo contract in GenLayer Studio.

| Test | Call | Result | Screenshot |
| --- | --- | --- | --- |
| A | create_snapshot, sale.html, "Sale is final." | filed as folder 0 (ACTIVE) | evidence/v3_A_created |
| B | create_snapshot, resale.html, "Sale is final." | QUOTE_NOT_FOUND | evidence/v3_B_resale_rejected |
| C | create_snapshot, promise.html, part of a paragraph | QUOTE_NOT_FOUND | evidence/v3_C_piece_rejected |
| D | verify_snapshot 0 | SAME | evidence/v3_D_same |

Wrapped lines, abbreviations, text inside quotations and cut-off pages are covered by the
offline checks in tests/test_logic.py. Screenshots without the v3_ prefix are from earlier versions.
