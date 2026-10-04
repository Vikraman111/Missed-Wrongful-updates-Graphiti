# All runs (95% Wilson intervals in brackets)

| run | setup | extraction | caught_right_fact | missed_update | wrongful_invalidation | qa_all | qa_valid_only | episode_errors |
|---|---|---|---|---|---|---|---|---|
| abl_kept_8b_6k | qwen3-8b-12k · fact/episode, MAB-kept facts · patch=none · laptop | 72.4% [67–77] (231/319) | 80.4% [67–89] (37/46) | 0.0% [0–8] (0/46) | 30.1% [24–37] (52/173) | 51.0% [41–61] (51/100) | 51.0% [41–61] (51/100) | 1 |
| abl_kepttime_8b_6k | qwen3-8b-12k · fact/episode, MAB-kept facts, shared chunk times · patch=none · laptop | 72.4% [67–77] (231/319) | 46.8% [33–61] (22/47) | 27.7% [17–42] (13/47) | 19.1% [14–26] (33/173) | 51.0% [41–61] (51/100) | 47.0% [38–57] (47/100) | 0 |
| kg_base_14b_6k | qwen3-14b-12k · fact/episode · patch=none · Kaggle T4 | 88.1% [85–91] (401/455) | 71.4% [63–78] (95/133) | 7.5% [4–13] (10/133) | 26.6% [22–32] (69/259) | 84.0% [76–90] (84/100) | 78.0% [69–85] (78/100) | 0 |
| kg_base_8b_6k | qwen3-8b-12k · fact/episode · patch=none · Kaggle T4 | 73.2% [69–77] (333/455) | 75.0% [66–82] (75/100) | 0.0% [0–4] (0/100) | 34.8% [29–41] (73/210) | 71.0% [61–79] (71/100) | 66.0% [56–75] (66/100) | 0 |
| kg_fix1729_8b_6k | qwen3-8b-12k · fact/episode · patch=pr1729 · Kaggle T4 | 73.2% [69–77] (333/455) | 69.6% [60–78] (71/102) | 28.4% [21–38] (29/102) | 0.9% [0–3] (2/212) | 62.0% [52–71] (62/100) | 62.0% [52–71] (62/100) | 0 |
| kg_fix1940_8b_6k | qwen3-8b-12k · fact/episode · patch=pr1940 · Kaggle T4 | 73.2% [69–77] (333/455) | 74.7% [65–82] (74/99) | 4.0% [2–10] (4/99) | 30.1% [24–37] (63/209) | 68.0% [58–76] (68/100) | 58.0% [48–67] (58/100) | 1 |
| kg_fixboth_8b_6k | qwen3-8b-12k · fact/episode · patch=both · Kaggle T4 | 73.6% [69–77] (335/455) | 74.3% [65–82] (75/101) | 23.8% [17–33] (24/101) | 0.5% [0–3] (1/209) | 67.0% [57–75] (67/100) | 62.0% [52–71] (62/100) | 0 |
| mabchunk_8b_6k | qwen3-8b-12k · MAB chunks · patch=none · laptop | 40.1% [35–46] (128/319) | 0.0% [0–32] (0/8) | 87.5% [53–98] (7/8) | 14.3% [9–23] (14/98) | 38.0% [29–48] (38/100) | 36.0% [27–46] (36/100) | 0 |
| pilot_8b_6k | qwen3-8b-12k · fact/episode · patch=none · laptop | 72.1% [68–76] (328/455) | 77.0% [68–84] (77/100) | 1.0% [0–5] (1/100) | 37.7% [31–44] (78/207) | 67.0% [57–75] (67/100) | 61.0% [51–70] (61/100) | 1 |
| pilot_8b_6k_r2 | qwen3-8b-12k · fact/episode · patch=none · laptop | 72.5% [68–76] (330/455) | 75.0% [66–82] (75/100) | 3.0% [1–8] (3/100) | 36.4% [30–43] (75/206) | 65.0% [55–74] (65/100) | 58.0% [48–67] (58/100) | 0 |
| answer_baselines_8b:full_context | qwen3-8b-12k · answer-only full_context |  |  |  |  | 30.0% [22–40] (30/100) |  |  |
| answer_baselines_8b:bm25_facts | qwen3-8b-12k · answer-only bm25_facts |  |  |  |  | 56.0% [46–65] (56/100) |  |  |
| kg_answer_baselines_14b:full_context | qwen3-14b-12k · answer-only full_context |  |  |  |  | 37.0% [28–47] (37/100) |  |  |
| kg_answer_baselines_14b:bm25_facts | qwen3-14b-12k · answer-only bm25_facts |  |  |  |  | 74.0% [65–82] (74/100) |  |  |
| kg_answer_baselines_8b:full_context | qwen3-8b-12k · answer-only full_context |  |  |  |  | 30.0% [22–40] (30/100) |  |  |
| kg_answer_baselines_8b:bm25_facts | qwen3-8b-12k · answer-only bm25_facts |  |  |  |  | 55.0% [45–64] (55/100) |  |  |
