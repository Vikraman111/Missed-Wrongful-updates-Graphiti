# Scorer hand-check (about 30 minutes)

Open `handcheck_50.csv` (LibreOffice Calc / Excel / Google Sheets). For each row, read the **question** column and type `yes` or `no` in `your_answer_yes_no`. Add a short `note` when you answer `no`.

- **wrongful** rows: Fact A was marked "no longer true" by Graphiti because of Fact B. Answer `yes` if Fact B is about something else (so killing Fact A was a mistake).
- **caught** rows: Graphiti ended Fact A when Fact B arrived. Answer `yes` if Fact B really is an update of Fact A (same subject and relation, new value).
- **match** rows: answer `yes` if the stored edge says the same thing as Fact A.

Judge only by the text; the facts are deliberately counterfactual (e.g. "Bengaluru is in Oceania"), so ignore real-world truth.
This tells us how accurate the automatic scorer is; the accuracy goes into the paper.
