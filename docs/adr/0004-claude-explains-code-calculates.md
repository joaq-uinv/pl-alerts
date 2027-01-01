# Claude reads and explains; the code calculates

A language model can produce a convincing number that is wrong. Claude only turns a screenshot into
names and explains advice. Every projection, probability and price comes from the code, through tools,
and nothing read from an image is saved until the user confirms it.

**Consequences**
- Commands and scheduled messages work without Claude credit. A new feature should have a
  way to work without it too.
- The chat and `/probar` share the same sums and give the same answers.
- A monthly cap in `config.json` stops the calls when the estimated cost reaches it.
