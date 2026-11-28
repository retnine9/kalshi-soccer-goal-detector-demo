# High-Fidelity vs Low-Fidelity Decomposition, Test: Shared Out-of-Sample Matches (MEASURED)

Matches with goals: 1900. Same goal labels (`t0 = label_start_us`) and same scorer (`score_raw.score_run_raw`; low-fidelity = 100 ms grid scores, high-fidelity = every raw row).

## 1. Detector, and which goals each catches

| FA/h | model | median alert - t0 | by +2 s | +3 s | +4 s | +6 s | total caught | false alarms (charged) |
|---|---|---|---|---|---|---|---|---|
| 0.5 | low_fid | 6.90 s | 140 | 919 | 1216 | 2004 | 4696 / 5567 | 2360 |
| 0.5 | high_fid | 6.71 s | 150 | 862 | 1100 | 1700 | 3820 / 5567 | 2353 |
| 1 | low_fid | 6.85 s | 207 | 1010 | 1310 | 2093 | 4842 / 5567 | 4716 |
| 1 | high_fid | 6.76 s | 200 | 975 | 1251 | 2005 | 4601 / 5567 | 4680 |
| 2 | low_fid | 6.60 s | 308 | 1143 | 1437 | 2182 | 4819 / 5567 | 9463 |
| 2 | high_fid | 6.73 s | 236 | 1040 | 1329 | 2102 | 4785 / 5567 | 9478 |

| FA/h | goals | both catch | only low_fid | only high_fid | neither | median (high_fid - low_fid) alert, both caught | high_fid earlier by > 50 ms | low_fid earlier by > 50 ms |
|---|---|---|---|---|---|---|---|---|
| 0.5 | 5567 | 3578 | 1118 | 242 | 629 | -0.06 s | 55% | 5% |
| 1 | 5567 | 4362 | 480 | 239 | 486 | -0.05 s | 53% | 7% |
| 2 | 5567 | 4472 | 347 | 313 | 435 | -0.05 s | 53% | 9% |

## 2. What the alerts are (scorer classes)

| FA/h | model | alerts | duplicate | early_mask | excluded | false | first | goal_no_label | hard_negative | late |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.5 | low_fid | 7429 | 7 | 5 | 100 | 1685 | 4691 | 373 | 309 | 259 |
| 0.5 | high_fid | 6655 | 10 | 6 | 85 | 1699 | 3814 | 482 | 222 | 337 |
| 1 | low_fid | 10026 | 12 | 7 | 126 | 3832 | 4835 | 468 | 330 | 416 |
| 1 | high_fid | 9926 | 22 | 7 | 143 | 3706 | 4594 | 645 | 308 | 501 |
| 2 | low_fid | 14805 | 17 | 7 | 144 | 8431 | 4812 | 523 | 349 | 522 |
| 2 | high_fid | 15104 | 30 | 6 | 221 | 8125 | 4779 | 841 | 412 | 690 |

## 3. Dollars (settle valuation, large account; same replay for both)

- low_fid pick on reserved val: 0.5 FA/h + toolate+stale2c (val $1,527).
- high_fid pick on reserved val: 0.5 FA/h + toolate+stale2c (val $-8,695).

**0.5 FA/h, filter all**

| model | $ total | trades | catches: n / $ | false alarms: n / $ | other: n / $ | catch before t0: n / $ | catch 0-2 s: n / $ | catch 2-3 s: n / $ | catch 3-4 s: n / $ | catch 4-6 s: n / $ | catch 6-10 s: n / $ | catch > 10 s: n / $ |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| low_fid | -534,097 | 7428 | 4695 / -52,474 | 2360 / -495,701 | 373 / 14,077 | 23 / -3,300 | 97 / 4,076 | 778 / 3,937 | 295 / -13,694 | 784 / 68,330 | 1202 / -36,538 | 1511 / -74,512 |
| high_fid | -536,876 | 6653 | 3820 / -22,860 | 2353 / -500,486 | 480 / -13,530 | 21 / -1,533 | 122 / 1,016 | 713 / 444 | 237 / -6,695 | 601 / 62,695 | 893 / -25,564 | 1227 / -51,885 |
- context, low_fid: catches before the reprice (alert - VMS < 0) 889 / $41,188; after 3806 / $-93,662; wrong-side catches 66 / $-13,843.
- context, high_fid: catches before the reprice (alert - VMS < 0) 939 / $103,191; after 2881 / $-126,052; wrong-side catches 115 / $-18,950.

**1 FA/h, filter all**

| model | $ total | trades | catches: n / $ | false alarms: n / $ | other: n / $ | catch before t0: n / $ | catch 0-2 s: n / $ | catch 2-3 s: n / $ | catch 3-4 s: n / $ | catch 4-6 s: n / $ | catch 6-10 s: n / $ | catch > 10 s: n / $ |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| low_fid | -879,905 | 10025 | 4841 / -46,093 | 4716 / -842,281 | 468 / 8,469 | 32 / -5,712 | 150 / 22,992 | 806 / 4,176 | 296 / -11,250 | 780 / 67,876 | 1224 / -37,780 | 1546 / -85,562 |
| high_fid | -952,003 | 9924 | 4601 / -46,059 | 4680 / -897,959 | 643 / -7,986 | 34 / -2,642 | 158 / -2,982 | 776 / -2,275 | 275 / -4,296 | 754 / 71,240 | 1138 / -47,745 | 1459 / -55,996 |
- context, low_fid: catches before the reprice (alert - VMS < 0) 1065 / $61,321; after 3776 / $-107,413; wrong-side catches 92 / $-15,010.
- context, high_fid: catches before the reprice (alert - VMS < 0) 1193 / $107,918; after 3408 / $-153,977; wrong-side catches 148 / $-20,253.

**2 FA/h, filter all**

| model | $ total | trades | catches: n / $ | false alarms: n / $ | other: n / $ | catch before t0: n / $ | catch 0-2 s: n / $ | catch 2-3 s: n / $ | catch 3-4 s: n / $ | catch 4-6 s: n / $ | catch 6-10 s: n / $ | catch > 10 s: n / $ |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| low_fid | -1,341,659 | 14804 | 4818 / 23,723 | 9463 / -1,371,240 | 523 / 5,857 | 50 / -590 | 226 / 58,491 | 844 / 18,609 | 290 / -7,401 | 744 / 70,819 | 1150 / -40,473 | 1507 / -74,898 |
| high_fid | -1,572,210 | 15100 | 4784 / -60,024 | 9477 / -1,501,184 | 839 / -11,001 | 40 / -4,725 | 189 / -2,261 | 804 / 1,117 | 289 / -3,045 | 773 / 65,184 | 1177 / -50,626 | 1506 / -64,376 |
- context, low_fid: catches before the reprice (alert - VMS < 0) 1221 / $111,168; after 3597 / $-87,444; wrong-side catches 103 / $-17,150.
- context, high_fid: catches before the reprice (alert - VMS < 0) 1338 / $101,120; after 3446 / $-161,144; wrong-side catches 172 / $-28,886.

**0.5 FA/h, filter toolate+stale2c**

| model | $ total | trades | catches: n / $ | false alarms: n / $ | other: n / $ | catch before t0: n / $ | catch 0-2 s: n / $ | catch 2-3 s: n / $ | catch 3-4 s: n / $ | catch 4-6 s: n / $ | catch 6-10 s: n / $ | catch > 10 s: n / $ |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| low_fid | -50,691 | 772 | 245 / -9,346 | 479 / -37,821 | 48 / -3,524 | 9 / -995 | 8 / 3,205 | 48 / -2,798 | 16 / -2,178 | 34 / -601 | 59 / -884 | 71 / -5,095 |
| high_fid | -98,335 | 1136 | 258 / -11,741 | 709 / -81,604 | 169 / -4,990 | 10 / -415 | 8 / -790 | 69 / -5,436 | 10 / 799 | 22 / -807 | 40 / 18 | 99 / -5,109 |
- context, low_fid: catches before the reprice (alert - VMS < 0) 107 / $-3,835; after 138 / $-5,511; wrong-side catches 9 / $-2,347.
- context, high_fid: catches before the reprice (alert - VMS < 0) 102 / $-3,522; after 156 / $-8,219; wrong-side catches 25 / $-6,359.

## 4. Side call and concentration

| FA/h | model | caught goals with the right side | top-10 matches' share of abs $ (filter all) | matches > 0 |
|---|---|---|---|---|
| 0.5 | low_fid | 98.6% | 14% | 637 of 1928 |
| 0.5 | high_fid | 97.0% | 13% | 610 of 1913 |
| 1 | low_fid | 98.1% | 13% | 615 of 1978 |
| 1 | high_fid | 96.8% | 11% | 555 of 1992 |
| 2 | low_fid | 97.9% | 10% | 652 of 2011 |
| 2 | high_fid | 96.4% | 9% | 511 of 2018 |
