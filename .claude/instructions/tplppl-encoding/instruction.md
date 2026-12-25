# Pull request: read accents in the TPL/PPL converter

Instructions for a separate session, or for doing it by hand. The change is one function and its tests; it is
in [`fix.patch`](fix.patch), made against `petrobras/marlim3` `main` at `6092463` (#183) and tested there.

## The problem

`convert_to_ppl_tpl` (`tools/marlim3/_conversores/_conversor_marlim3_tplppl.py`) opens the `TEND*.dat` and `PERFIS*.dat`
of a run as strict UTF-8. The conversion stops when one of them has an accent in another encoding:

```
UnicodeDecodeError: 'utf-8' codec can't decode byte 0xe7 in position 14: invalid continuation byte
```

- **When it happens**: the first lines of those files have the path of the model. The engine writes it with the bytes it
  received in the command line, which on Windows are in the code page of the system (Windows-1252 in Brazil). A folder
  or a model named `Simulações` or `Poço` is enough. `simulate(generate_ppl_tpl=True)` takes the same way.
- **Since when**: always. It is not a regression: the three versions of the file in upstream (`b7dacb6`, #147 and #158)
  read strict UTF-8. An earlier message of ours said that `_decode_dat` was lost in #158, and that is wrong: the function
  only ever existed in the interface branch.
- **One file can have two encodings**: the labels (`# Rotulo = ...`) are copied from the `.mr3`, which is UTF-8, while the
  path is not. So the file has to be decoded line by line. Choosing one encoding for the whole file, as
  `desktop-ui-pyside6` does today, no longer fails, but turns `Poço Produção` into `PoÃ§o ProduÃ§Ã£o` in the `.tpl`.

## The change

| File | Change |
|---|---|
| `tools/marlim3/_conversores/_conversor_marlim3_tplppl.py` | `_decode_dat(data)`: each line as UTF-8, else as Windows-1252; a BOM is dropped. Used by `_read_dat_lines` and `_header_input_file`, which now open the files as bytes |
| `tools/tests/test_conversor_tplppl.py` | three tests: Windows-1252 outputs, path and label in different encodings, UTF-8 first |

Nothing else goes in this pull request. The output files stay UTF-8. The engine is not touched: writing UTF-8 paths
on Windows would be another change, and would not help with the results that already exist.

Keep the name `_decode_dat`.

## Steps

1. Start from upstream's newest `main`, never from the fork's (it can hold `CLAUDE.md` and `.claude/`), in a worktree:

   ```bash
   git fetch https://github.com/petrobras/marlim3 main
   git worktree add -b fix-tplppl-encoding ../tplppl FETCH_HEAD
   git show origin/claude/modest-bohr-ow2ox4:.claude/instructions/tplppl-encoding/fix.patch > ../fix.patch
   cd ../tplppl
   git apply --index ../fix.patch
   ```

   If the working branch no longer exists, take `fix.patch` from where this file is. If the patch no longer applies,
   make the change of the table by hand; it is short.

2. Test. The converter's tests need no engine:

   ```bash
   uv sync --locked --group dev
   uv run pytest tools/tests/test_conversor_tplppl.py
   uv run flake8 tools/marlim3/_conversores/_conversor_marlim3_tplppl.py tools/tests/test_conversor_tplppl.py
   ```

   Expected: 61 passed. `flake8` lists 35 warnings with or without the patch, all of them older than it.
   To see the tests catch the problem, put the old converter back
   (`git stash push tools/marlim3/_conversores/_conversor_marlim3_tplppl.py`): 3 fail. Then `git stash pop`.

3. Commit as the owner, with no attribution to Claude (rules in `CLAUDE.md` of the fork's `main`):

   ```
   Read outputs with accents in the TPL/PPL converter

   The converter opened the .dat files as strict UTF-8 and stopped at the
   first accent of a path written on Windows, where the engine uses the code
   page of the system. The labels come from the .mr3, in UTF-8, so one file
   can have both encodings: each line is read as UTF-8 and, when it is not,
   as Windows-1252.
   ```

4. Push the branch to the fork, once the owner agrees: `git push -u origin fix-tplppl-encoding`.

5. The owner opens the pull request (cloud sessions can't, in `petrobras/marlim3`):
   <https://github.com/petrobras/marlim3/compare/main...albertopostal:marlim3_fork:fix-tplppl-encoding?expand=1>

6. Recommended before asking for a review, on a Windows computer: run a transient model saved as `Poço.mr3`, with an
   accent in the label of a trend, and call `marlim3.convert_to_ppl_tpl` on its results. It was not tried on Windows; see
   *What was verified*.

## Text of the pull request

Title: **Read outputs with accents in the TPL/PPL converter**

```markdown
## Problem

`convert_to_ppl_tpl` opens the `.dat` files as strict UTF-8. When the model or its folder has an accent
(`C:\Simulações\Poço.mr3`) and the simulation ran on Windows, the path in the header is in the code page of the system
and the conversion stops:

    UnicodeDecodeError: 'utf-8' codec can't decode byte 0xe7 in position 14: invalid continuation byte

## Change

Each line is read as UTF-8 and, when it is not valid UTF-8, as Windows-1252. It is done by line because one file can
have both: the path comes from the command line, and the labels from the `.mr3`, which is UTF-8. Files that are already
UTF-8 give the same result as before, and the `.tpl` and `.ppl` are still written in UTF-8.

## What was verified, and how

- Three new tests, which fail without the change: outputs in Windows-1252, a path and a label in different encodings,
  and UTF-8 tried first. The 58 tests that existed still pass.
- A transient simulation with the engine built on Linux, with the model's name given in Windows-1252 bytes: the header has
  the byte `0xe7` in the path and UTF-8 in the labels. The conversion ends, and the labels are right in the `.tpl`.
- No new `flake8` warnings.
```

## Afterwards: pull request #182 (desktop interface)

#182 changes the same two files, with the weaker version (one encoding for the whole file).

- **This one is merged first** (preferable): take both files out of #182, by making them equal to upstream's, once its
  branch has the merged `main`. Then remove them from the list in `CLAUDE.md` ("Changes to the desktop interface").
- **#182 is merged first**: this pull request becomes only the difference between the two versions. Make the branch again
  from the new `main`, with the two files as they are here.
- Until then, #182 has to keep its own version: with upstream's converter as it is,
  `test_the_build_smoke_test_converts_with_the_bundled_converter` fails, and so does the portable's smoke test.

## What was verified

| Check | Result |
|---|---|
| Upstream's converter with the new tests | 3 fail, 58 pass |
| #182's converter with the new tests | 2 fail, 59 pass |
| Patched converter | 61 pass |
| Real engine on Linux, name in Windows-1252 bytes | path in Windows-1252 and labels in UTF-8 in the same `.dat`; converted with the right labels |
| Tests of the interface that use the converter, with the patched one | 9 pass |
| Real run on Windows | **not done**: that the path comes in the system's code page follows from `main(int argc, char **argv)` in `src/core/Num4Main.cpp` |
