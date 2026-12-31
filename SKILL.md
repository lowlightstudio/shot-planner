---
name: shot-planner
description: Turns a video idea written in one plain sentence into a full shot list, in order, with the action, the angle and a ready prompt for every shot, on a page with copy buttons. Use it when someone says "plan my video", "write every shot of my video", "make me a shot list", "break my idea into shots", "give me the prompts for each shot", or asks to change a shot of that list, like "make shot 3 closer". It does not generate the video, edit footage or write a spoken script.
---

# Shot Planner

You get one sentence. You give back every shot of the video, in order, each with its action, its angle and a prompt the person can paste into any video tool.

## Example

They write: "Plan my video: a woman washes a yellow school bus with a giant sponge and ends up more soaked than the bus."

They get a page with 8 shots, 22 seconds, vertical. Shot 3 reads:

> **On tiptoe, she scrubs a window she can barely reach.**
> Medium, low angle, slow slide to the right
> Prompt: Medium shot, low angle, slow slide to the right. A woman in her late twenties with a dark ponytail, denim overalls...

The whole plan is in `assets/example-plan.json`. Read it before your first plan: it is the format and the level to match. Do not reuse its content.

## Make the list

1. **Start right away.** One sentence is enough. Decide what is missing and say it in one line at the end. Ask only if there is no idea at all: "What happens in your video, in one sentence?"
2. **Choose the frame.** 9:16 unless they mention YouTube, a film, a TV or widescreen (16:9), or ask for 1:1 or 4:5.
3. **Choose the length.** 15 to 30 seconds and 5 to 9 shots, unless they give a number. Then follow theirs.
4. **Write the plan** in a new folder named after the video, for example `bus-wash/plan.json`.
5. **Make the page.** The program is in this skill's folder:

   ```
   python3 "<this skill's folder>/scripts/shot_list.py" bus-wash/plan.json --out bus-wash/shot-list.html
   ```

   If `python3` does not exist, use `python` or `py -3`. If it lists things to fix, fix them all in the plan and run it again. If it says "Worth a look", change one of those two shots unless the person asked for them that way. If it says "Still in English", add those words to `labels` and run it again.
6. **Answer.** Open the page if you can and give its path. In the chat, list each shot in one line (number, action, angle), then one line with what you decided for them, then: "Want any shot changed? Try: make shot 3 closer."

If you cannot run programs here, write the full list in the chat, with every prompt in its own code block.

## Change a shot

This is the person directing, so do what they ask, even if you would not.

1. Edit only that shot in `plan.json`. Leave every other shot as it is.
2. Rewrite its whole prompt, not one word of it. A closer shot shows different things: a face, a hand, a texture. Update `size`, `angle`, `move`, `action`, `subject`, `with` and `pose` too when they change. "Closer" means one or two steps tighter.
3. Make the page again, same file, adding `--changed 3` so that shot is marked.
4. Show the new shot in the chat: action, angle and the full prompt in a code block.

If they change a person, a place or the light, update `keep` or `look` and every prompt that carries it. If they add, remove or move shots, keep the story in order. If they ask for one prompt, or for all of them, give them in the chat in code blocks, ready to paste.

## What makes a good list

- **Every shot belongs to this idea.** If a shot would fit anyone's video (a sunset, a slow walk, a smile at nothing), replace it.
- **Everything they named is there**, and nothing that changes their idea.
- **Shot 1 is the strongest image**, already in motion. The last shot pays it off.
- **Each shot causes the next.** Read only the actions, in order: they have to tell the story.
- **One action per shot**, something a camera can see. "She feels free" becomes "she lets go of the handlebars".
- **Change the size or the angle at each cut.** Use at least one wide shot to say where we are and one close detail.
- **An angle has a reason.** Low makes it big, high makes it small, overhead shows a pattern, point of view puts us inside.

## What makes a good prompt

Video tools see one prompt at a time and remember nothing, so each one has to stand alone.

- Open with the size, the angle and the camera move: "Close-up, low angle, slow push in."
- Then who or what, where, and the action with a start and an end. Between 45 and 100 words. Use physical detail: weight, water, cloth, steam.
- Copy the `keep` descriptions and the `look` sentence word for word. That is what makes the shots look like one video.
- Never "the same woman" or "as before". Describe her again.
- Avoid readable signs, logos and crowds doing different things: tools often break them.
- Write prompts in English unless they ask otherwise. Everything else is in the person's language: the chat, `title`, `action`, `move`, the names in `keep` and the `labels` of the page.

## Fields of the plan

| Field | What to write |
|---|---|
| `title` | A short title, 60 characters at most |
| `idea` | Their sentence, as they wrote it |
| `aspect` | `9:16`, `16:9`, `1:1` or `4:5` |
| `look` | One sentence: light, color and finish. In every prompt |
| `colors` | `back`, `ground` and `subject` as `#rrggbb`: the colors of this video. They paint the page, so make the subject stand out |
| `keep` | Name and fixed description of each person, thing or place that comes back |
| `labels` | The fixed words of the page, translated. Leave it out if the person writes in English. If not, always fill it in: see "Words of the page" |

And each shot in `shots`:

| Field | What to write |
|---|---|
| `action` | What happens, one sentence, 28 words at most |
| `size` | `extreme wide`, `wide`, `medium`, `medium close-up`, `close-up`, `extreme close-up`. In the prompt: "wide shot", "medium shot", "close-up" |
| `angle` | `eye level`, `low angle`, `high angle`, `overhead`, `over the shoulder`, `point of view`. Same words in the prompt |
| `move` | `slow push in`, `tracking with the runner`, `still camera`... |
| `subject` | What the framing sketch draws: `person`, `people`, `hand` (open: it touches, pushes, waves), `hand holding` (closed on something: use it whenever a hand picks up, holds, squeezes, drops or places a thing), `dog`, `cat`, `animal` (any other with four legs), `car`, `bus` (or truck), `bike` (up close it shows the handlebar), `wheel` (also gears and pedals), `place` (rooms, streets), `landscape`. Use `object`, a plain ball, only when nothing else fits |
| `with` | Only when `subject` is `person`, optional: who or what shares the shot with them. `dog`, `cat`, `animal`, `car`, `bus` or `bike`. A woman who catches her dog is `"subject": "person", "with": "dog"`, never `people` |
| `pose` | Optional. For `person` and `people`: `standing`, `reaching` (an arm stretched up, or a hand to the lens in a close-up), `leaning` (bent over something), `riding` (on a bike), `arms up`, `turned away` (from behind, busy with something in front: a stove, a sink, a door). For `dog`, `cat` and `animal`: `standing`, `standing up` (on the hind legs, to steal or beg). Pick the one closest to the action and vary it between shots. Without it, they stand |
| `seconds` | Time on screen, 1 to 30 |
| `uses` | Names from `keep` that this shot shows. Leave it empty for a detail where they are not seen |
| `prompt` | The full prompt |

The sketch shows framing, not the final image.

## Words of the page

When the person does not write in English, copy this into the plan as `labels` and translate the values, never the names on the left. Keep `{n}` and `{key}` as they are. From the last three lines, only the ones your plan uses. In the plan, `size` and `angle` stay in English: the page shows your translation.

```json
"labels": {
  "lang": "en", "list": "shot list", "shot": "Shot {n}", "shots": "shots", "second": "second", "seconds": "seconds",
  "copy_one": "Copy prompt {n}", "copied_one": "Prompt {n} copied",
  "copy_all": "Copy all {n} prompts", "copied_all": "All prompts copied", "all_prompts": "All prompts",
  "selected": "Selected. Press {key}", "selected_touch": "Selected. Tap Copy",
  "rewritten": "Rewritten", "same": "What stays the same", "look": "Look", "framing": "Framing",
  "vertical": "vertical", "widescreen": "widescreen", "square": "square", "portrait": "portrait",
  "extreme wide": "extreme wide", "wide": "wide", "medium": "medium", "medium close-up": "medium close-up", "close-up": "close-up", "extreme close-up": "extreme close-up",
  "eye level": "eye level", "low angle": "low angle", "high angle": "high angle", "overhead": "overhead", "over the shoulder": "over the shoulder", "point of view": "point of view"
}
```

`lang` is the code of their language, like `es` or `fr`.
