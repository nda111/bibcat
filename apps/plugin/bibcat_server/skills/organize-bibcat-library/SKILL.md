---
name: organize-bibcat-library
description: Tidy, clean up, organize, sort, classify or regroup my bibcat library and its collections by topic, or split one collection into collections inside it, or suggest topics or categories for the papers in one (내 서재 정리해 줘, 라이브러리 정리, 서재 정리, 정리해 줘, 분류, 주제별로 묶기, 이 컬렉션 안에서 카테고리 나눠줘, 하위 컬렉션으로 나누기, 이 컬렉션 논문들 주제 제안해 줘, 카테고리 추천). Use when the person asks for that; not for listing, finding, reading or citing references.
metadata:
  title: Organize a bibcat library
  title-ko: bibcat 서재 정리
  description-ko: bibcat 서재를 정리해요. 컬렉션을 주제별로 정리하고 다시 묶어요. "내 서재 정리해 줘", "라이브러리 정리해 줘", "이 컬렉션 안에서 카테고리 나눠줘"처럼 정리를 부탁받았을 때 써요.
---

# Organize a bibcat library

**Do this now, in this turn, without asking first: call `bibcat_outline`, then call `bibcat_organize` with your plan.** The card it
shows is how the person answers; a reply in words before it is not the task.

The person asked you to arrange their bibcat library. Read it with `bibcat_outline`, then call `bibcat_organize` once with the whole
plan. They see it as one card, can untick parts, and undo it in one step. Calling `bibcat_organize` is the task: a description of the
library is not.

## 1. Read

- Call `bibcat_outline` until there's no `more`. The first page has the collections (id, path, how many references in each) and
  how many are unfiled. Each reference is one line: `title | year | venue | #tags | in: collection paths | id: <short id>`.
- To split ONE collection (e.g. "X 안에서 카테고리 나눠줘"), call `bibcat_outline` with `collection: X`: only its references come,
  each with a few words of its abstract (`about:`). The plan then makes collections inside it and moves the references there:
  `["new: X/Topic one", "X/Topic one: <id>, <id>", "new: X/Topic two", "X/Topic two: <id>"]`: each moves out of X into the new one.
  Put every reference in one; if some are left, say how many in your answer.
- Don't read every reference in full. Use `bibcat_get` only for a few whose topic the title doesn't tell.
- Collections marked `shared` belong to a share with others. Leave them as they are unless the person names them: changes there are
  seen by everyone in it, and one shared to view only can't be changed.

## 2. Don't stop to describe it

The card is how you ask: the person sees the whole plan, unticks what they don't want, and can undo it at once. So after reading,
make the plan and call `bibcat_organize` in the same turn. Don't answer with a description of the library, or a plan in words, instead.

Ask first only if a choice changes the whole plan and the person didn't say, and only when you have `ask_person` (a form; wait for
the answer): one level of topics or subtopics; keep the existing collections or arrange anew; one collection per reference or every
one that fits. Otherwise choose: one level, keep what's there, one collection each. A library of a few dozen references rarely needs
more than one level.

## 3. Plan

- Group by what the papers are about (methods, problems, fields), from the titles and venues. Don't group by year or venue unless asked.
- Name collections plainly, as the person would ("Diffusion models", "Speech recognition"), in the language of their existing names.
  No "/" in a name.
- Use what's there: put references in an existing collection that fits before making a new one. Rename or merge one that's close.
- Aim for groups of about 5 to 40. Don't make a collection for one paper, and leave what fits nowhere unfiled rather than inventing
  "Misc".
- Nothing leaves the library: arranging only files references into collections and out of them. The trash and duplicates are
  other tasks: say so if you notice some (`bibcat_duplicates`), don't fold them into this plan.

## 4. One call

Make the whole plan in one `bibcat_organize` call. Keep it short: one line a collection, its references' ids after a colon,
for example `["Speech: <id>, <id>", "Diffusion models: <id>"]`, each `<id>` a short id as `bibcat_outline` gave it, never made up
(a collection there's none of is made; one there is, used). If the library has no references, there is nothing to organize: say so.
Add other steps only where needed: `rename: Old => New`, `merge: A => B`, `move: A => B`.

The person sees it as a tree, before and after, with a box for each part. After it:
- Say in a line or two what was done, and what they unticked was left as it was.
- Say it can be undone in one step (the Undo on the answer, or bibcat's Undo).
