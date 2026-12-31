---
name: dedupe
description: "Find references that are in the library twice and merge them on one card."
metadata:
  title: "Merge duplicates"
  title-ko: "중복정리"
  description-ko: "서재에 두 번 들어간 참고문헌을 찾아 카드 한 장으로 합쳐요"
---
Find the references that are in my bibcat library more than once with bibcat_duplicates. If there are none, say so in one line.
Otherwise merge every group with one bibcat_merge call: in each group keep the one with the most (its DOI, venue, PDF, notes).
Don't ask first: the card is how I choose. Afterwards say in a line how many groups were merged, and that it is undone in one step.
{input}
