# Studio results (fill after the tests)

Demo contract: 0x...
Live contract: 0x...
Test page: https://.../promise.html

| Test | Call | Result seen | Screenshot |
| --- | --- | --- | --- |
| A | create_snapshot good sentence | CREATED:0 | evidence/A_... |
| B | create_snapshot wrong sentence | QUOTE_NOT_FOUND | evidence/B_... |
| C | verify_snapshot 0 | SAME | evidence/C_... |
| D | create_snapshot unreachable page | RETRY_UNREADABLE | evidence/D_... |
| E1 | verify after page changed | SUSPECT_STRIKE_1 | evidence/E1_... |
| E2 | verify again at once | SUSPECT_WAIT_BEFORE_SECOND_CHECK | evidence/E2_... |
| F | verify after 2+ minutes | CHANGED | evidence/F_... |
| F2 | verify a CHANGED folder | ALREADY_CHANGED (rejected) | evidence/F2_... |
| G | create_snapshot resale.html with "Sale is final." | QUOTE_NOT_FOUND (steward case) | evidence/G_... |
| H | create_snapshot sale.html with "Sale is final." | CREATED:0 | evidence/H_... |
| I | promise.html, sentence without final dot | CREATED:1 | evidence/I_... |
| J | same again | ALREADY_FILED:1 | evidence/J_... |
| K | promise.html, only the end of the sentence | QUOTE_NOT_FOUND | evidence/K_... |
