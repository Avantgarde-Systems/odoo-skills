---
name: odoo-branch-review
description: Review the commits of the current git branch of an Odoo addons repository against its base branch (main, master or an Odoo version branch such as 19.0) - find the changed modules, review the diff with Odoo-specific checks, run their tests, write and run temporary tests for changed code that has none, then report findings and proposed fixes. Use when the user asks to review, check or test their branch, their latest commits or a pull request in an Odoo project, or before merging or pushing Odoo module changes.
argument-hint: "[base branch, e.g. 19.0 or main]"
---

# Review an Odoo branch: diff, tests, temporary tests, report

You review the work on the current branch the way a careful senior Odoo developer would before a merge. You do not
commit, push, merge or change the base branch. You change the working tree only for temporary tests and you
remove them before you finish.

## 1. Scope

Run the scope script from the repository root (pass the base branch if the user named one):

```bash
python3 <this skill's folder>/scripts/branch_scope.py [BASE]
```

It prints JSON: the base it chose and why it is the closest, the commits, the changed files per module, manifest
versions before and after, and quick findings (missing version bump, new model without access lines, SQL built with
string formatting, new `sudo()`, public routes, debug code, the Odoo 17 JS header). Tell the user in two lines
which base you compare against and which modules changed. If the base looks wrong, ask before going on.

If `uncommitted` is not empty, say so: review the committed branch, and keep the user's uncommitted changes
untouched (never stash, reset or check out over them).

## 2. Read the diff

For each changed module read `git diff <merge_base>..HEAD -- <module>` and the touched files in full where the
diff alone is not enough. Go through `references/checklist.md` and note every real problem with `file:line`, the
version it affects, why it is a problem and the fix. Check the quick findings of the script yourself: they are
hints, some are false positives. The Odoo series comes from the manifest `version` (`19.0.x` -> Odoo 19); version
differences are in the `odoo-version-porting` skill of the Odoo Addon Kit if it is installed.

## 3. Run the existing tests

Find out how this repository runs tests before inventing a way: look for a test script, a Makefile, a compose file,
CI configuration (`.github/workflows`, `.gitlab-ci.yml`) or a README section. Typical forms:

- a project script (for example `test.sh <modules> <versions>` from the Odoo Addon Kit),
- `odoo-bin -d <fresh db> -i <modules> --test-tags /<module> --stop-after-init` inside the project's container.

Always use a fresh database per run and the Odoo version of the branch. Run only the changed modules (and the
modules that depend on them, when the change touches something they use). If there is no way to run Odoo here,
say so and skip to the report; do not install Odoo or start services the user did not set up.

## 4. Temporary tests for uncovered changes

For changed behaviour that no existing test exercises, write temporary tests, following
`references/temporary-tests.md`:

- put them in `<module>/tests/test_tmp_branch_review.py` and add the import to `tests/__init__.py`;
- test the behaviour the commits claim (from the commit messages and the diff), edge cases, access rights of a
  normal user, and the upgrade of existing data when fields changed;
- run them with the same command as step 3;
- remove them afterwards: delete the file and restore `tests/__init__.py` with `git checkout -- <path>` (or remove
  only your line if the user had uncommitted changes there), then confirm with `git status` that the tree is as
  you found it.

A failing temporary test is a finding only after you have checked that the test itself is right.

## 5. Report

Give the user a short report, most important first:

1. **Verdict**: ready to merge / fix first / needs discussion.
2. **Blockers**: bugs, security problems, data loss on upgrade, a version that breaks. Each with `file:line`, what
   goes wrong (concrete inputs -> wrong result) and the fix.
3. **Should fix**: missing access lines, missing version bump, translations, tests that would protect the change.
4. **Tests**: existing tests per version (passed/failed), temporary tests and what they showed.
5. **Proposals**: what you would do next, in order.

Then offer to apply the fixes, or to keep the useful temporary tests as real tests (renamed, in the module's test
suite). Apply nothing before the user agrees.
