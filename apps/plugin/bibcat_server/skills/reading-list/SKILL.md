---
name: reading-list
description: "Make a reading list on a topic from the library in the order to read them."
metadata:
  title: "Reading list"
  title-ko: "읽을목록"
  description-ko: "서재에서 주제에 맞는 논문을 골라 읽을 순서대로 목록을 만들어요"
---
Make me a reading list on {input} from my bibcat library (or from {items} if I chose some). Find the papers with bibcat_find,
then order them to read: surveys and foundations first, then the main methods, then the newest. Show the list with a line for each:
title, year, and why it is in that place. Then put them in a new collection named "Reading: <topic>" with bibcat_make_collection,
shown as a card I can accept or not.
