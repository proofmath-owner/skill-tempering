# Filling CRITERIA.md

Use exactly these seven level-2 headings in order. A section is unfilled if it is empty or contains `TODO`. See the [bundled criteria](../examples/meeting-todos/work/CRITERIA.md) for a complete example.

## 1. Request

Use the user's own words. List the existing skills you considered and why they do not fit.

## 2. What counts as correct

Describe a good answer and what would make it wrong. This section must stand on its own. A model judge gets only this text and the anonymous input-answer pairs. Keep any mention of planted answers out of this section.

## 3. Measures

Name the measures you will track. Include goals for correct cases and false passes. To skip speed, write `Speed not needed: <reason>` on its own line. To skip tokens, write `Tokens not needed: <reason>` on its own line. Put both kinds of skip reasons outside fenced code blocks.

For a [field record](field.md), put the Field lines here outside code blocks before the first use.

## 4. Test set

Name the set and version. Say where items come from and what they cover. Before opening the material, pick at least two real items by file name or date, one for step 2 and one for the last run. Pick a spare if possible. No one who writes or fixes the skill and no agent working for the user opens a last-run item before that run. The item used in step 2 may join the set later.

## 5. When to stop

Write the goal and any budget. A passing stop needs zero open defects and a stop condition. If the budget runs out with defects open, stop as `not tempered`. List the open defects in `STOP.md` and leave the gates closed.

## 6. Do not touch

List files and behavior the work must preserve.

## 7. Open questions

Ask the user about undecided items. If the user is unavailable, write the assumption here and keep items that depend on it out of the set. If there are no open questions, say so.
