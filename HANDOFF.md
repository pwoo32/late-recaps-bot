# Handoff: state of the Late Recaps bot (Dec 30 2026)

For the next coding agent (Codex or anyone else). Read `AGENTS.md` first for setup, layout and the rules. This file
covers where things stand now, what changed most recently and what to work on next. Update it when you finish a
piece of work.

## Where things stand

- The bot runs on its own every day on GitHub Actions (`.github/workflows/daily.yml`), posting to the Late Recaps
  YouTube channel and cross-posting to TikTok, Instagram and Facebook. Nobody has to run anything by hand.
- **Performance is the problem, not reliability.** As of the Dec 30 review (`reports/review_2026-12-30_*/report.md`),
  89 clips are old enough to judge and the typical clip gets **4 views**. Most clips never get a Shorts feed test
  (under 10 views after 2 days). The best clips reach 100-150 views.
- **84% of views come from YouTube search**, 13% from the Shorts feed. Titles that name the exact event, guest or
  game ("2011 Jupiter Incident", "AngryGingers") are the ones that get found. The writer prompt in `script_agent.py`
  already pushes for this.
- **Retention in the first seconds is weak.** A median 42% stay past the swipe, and the biggest drop is around 2s.
  Breakout Shorts usually hold 70%+.
- What works so far: CaseOh and Jynxzi clips, morning (6am-noon ET) posts, hooks that say what happens, 31-45s
  length, clips found through Twitch clips or chat spikes. What doesn't: Kai Cenat on YouTube, stock titles ("Goes
  Crazy", "Can't Believe"), "WAIT FOR IT" hooks, clips over 45s. The review feeds all of this into
  `reports/builder/state.json` on its own.
- **TikTok has stopped showing the account.** The last 14 public posts all sat under 10 views. The bot holds TikTok
  to one test draft every 3 days until a post gets 10+ views. The fix is on Philip's side (check Account status in
  the TikTok app and appeal anything listed). Code can't fix it.

## What PR 48 changed (open, waiting on Philip's review as of Dec 30)

[PR 48](https://github.com/pwoo32/late-recaps-bot/pull/48), branch `claude/project-thread-oq48to`:

1. **Up to 3 Shorts a day instead of 1.** `daily.yml` sets `MAX_POSTS` to the repo variable `MAX_POSTS`, or 3 when
   that isn't set. The run already queued 3 clips and threw 2 away. Slots are spread 3+ hours apart, and the best
   clip gets the best slot.
2. **Cold open test** (`channel_builder.loudness`, `cold_open_at`, `add_cold_open`; `tuner.PARAMS["cold_open"]`).
   It flashes the clip's loudest 1.5s or 2.5s at the very start, before the narrator's setup line. It's taken only
   from the stream itself: after the opening line, never the freeze frame or the payoff. It's off by default, and the
   tuner switches it on only if it wins on 3+ clips.
3. **Tuner tests the least-tried setting first** (`tuner.recipes`). Before PR 48 the tuner barely tested anything,
   because it tests on clips 2 and 3, which never posted at 1 a day.
4. **Offline checks**: `tests/test_core.py` (13 tests), `tools/check.sh`, and the "Checks" workflow on every PR.
   An expanded `AGENTS.md` and a `CLAUDE.md` that points to it.

If PR 48 is still open when you start, branch from it or wait for the merge, so you don't redo or conflict with it.

## Watch after PR 48 merges

- **YouTube upload quota.** Each upload costs 1,600 units of the OAuth project's 10,000 a day. 3 daily posts plus up
  to 2 spike posts is 8,000. `cmd_publish` stops cleanly on `uploadLimitExceeded` / `quotaExceeded` and posts the
  rest on the next run, but look for that line in `builder.log`. If it shows up, set the repo variable `MAX_POSTS=2`.
- **Run time and memory.** Cutting 3 clips instead of 1 adds roughly 10-20 minutes. The job timeout is 170 minutes
  and runs took about 20 minutes before. Watch the `[mem]` lines for out-of-memory kills.
- **Cold open results.** After about a week, check the "Edit tuner" lines in the review report, or `edit.stats.
  cold_open` in `state.json`, to see whether `1.5` or `2.5` is beating `0`.
- **Feed tests per week** in the review report ("Is the Shorts feed testing our clips?"). This is the number that
  should move first.

## Next steps, in priority order

1. **Get more clips a feed test.** The Dec 30 review says YouTube holds back clips that look like reposts: a moment
   many channels already posted, a stock title or hook, a narrator line that only describes the screen. Ideas:
   - Penalise moments other clip channels already uploaded. `sources.crowd` scores creator saturation, but nothing
     checks whether *this moment* is already up. A YouTube search for the creator plus the moment's key words in the
     last 24h (100 quota units per search) before the council meets would catch it.
   - Have the writer's narrator line state an opinion or a prediction, not a description. `originality.py` already
     flags template narration. Consider a check for lines that only restate what's on screen.
2. **Fix the first 2 seconds.** If the cold open wins, make it the default and try shorter setup lines. Otherwise try
   putting the hook on screen without narration for the first ~1.5s. Add each idea as a `tuner.PARAMS` option so the
   channel's own numbers decide.
3. **Lean on search.** Most views come from search. Check that `upload_tags` and the description's first line carry
   the searchable names (guest, game, event). Consider a later title refresh for clips that got search views but
   weak click-through.
4. **Drop or down-weight Kai Cenat on YouTube** (0 of 13 clips got a feed test), but keep him for TikTok, where he
   does 2.7x. Right now one weight in `state.json` covers both platforms.
5. **TikTok**: once Philip clears the account status, the throttle in `post_tiktok` lifts on its own when a post
   gets 10+ views. Nothing to code until then.

## Rules that still apply (from AGENTS.md)

- Never weaken the originality gate (`originality.py`, `channel_builder.clip_problem`) to get clips posted.
- Never upload to any channel but Late Recaps (`CHANNEL_ID`).
- Never hand-edit `reports/`, `state.json` or the `*.log` files in a PR. The workflow writes them and commits to
  `main` several times a day.
- Never print, log or commit a secret.

## How to check your work

```
pip install requests
bash tools/check.sh                                              # syntax + tests, offline, ~2s
gh workflow run daily.yml --ref <your-branch> -f post=false      # dry run: builds and cuts, uploads nothing
gh run view <id> --log | grep -E "Scripts written by|Posting held|Cold open|uploaded https"
```

A dry run still runs the review and commits its reports, logs and `state.json` to the branch it ran on (the
"Save reports and state" step). On a PR branch that adds "Daily run" commits that will conflict with `main`'s.
Do the dry run on a throwaway copy of your branch, or revert those commits before merging.
