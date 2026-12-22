Text an assistant reads per issue, in estimated tokens (characters / 4), over 300 real issues.

| What it reads | Median | 90th percentile |
|---|---|---|
| every Python file | 1,202,454 | 4,303,731 |
| whole files of the top 5 | 23,866 | 64,131 |
| whole file of the top 1 | 6,994 | 24,518 |
| find_code | 192 | 245 |
| find_code + read 3 | 1,533 | 3,387 |
| find_code + read 5 | 2,355 | 5,040 |

The right function is among the first 3, 5 and 8 results for 50%, 58%, 63% of 290 issues.

This is the size of the answers, not a measured saving for an agent. Agents already search and read parts of files, and must keep looking when the right function isn't found.
