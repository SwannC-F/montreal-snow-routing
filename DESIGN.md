# Design

The page answers one question for a borough: how many plows, on which routes, by when, for how much. Everything on it serves that answer or lets the visitor change the question.

## Idea

A winter map. The borough's streets fill the screen on a snow-white ground; a card floats over it with the answer in one line. Canada red marks the answer and nothing else, so the eye goes from the red headline to the red fleet bar to the red plow on the map.

## Colour

| Token | Value | Use |
|---|---|---|
| snow | `#f6f7f9` → `#e7ecf2` | page and map ground, a soft diagonal gradient |
| card | white at 90 %, blurred | the answer card and the replay bar |
| ink | `#0f1f3a` | text, the second plow, the borough outline |
| ink-2, ink-3 | `#3c4f6e`, `#6c7f9c` | secondary text, labels |
| rule | `#d8e0ea` | separators, input borders |
| street | `#b9c6d6` | streets still under snow; priority streets in `#7d93b2`, thicker |
| red | `#d52b1e` | the chosen fleet, the active deadline, the play button, the first plow |
| late | `#c9b5ab` | fleets that miss the deadline |

Plows after the first two take distinct, mid-weight colours (blue, amber, teal, violet…) so routes stay apart on the map. Red is never used for anything that is not the answer or an action.

## Type

One family, Sora, for everything. Headline 34 px bold with tight tracking; body 15 px; labels 12 to 13 px in ink-3. Numbers use tabular figures wherever they line up in columns.

## Layout

- **Hero, desktop.** The map fills the viewport. The card sits on the left (460 px wide, 22 px radius, soft shadow). The replay bar runs under the map, right of the card.
- **Hero, phone.** The card comes first, full width; the map below it at 62 % of the screen height; the replay bar under the map.
- **Below the hero.** A table comparing the four routing methods for the chosen fleet, then the notes on data and method, then the credits.

## The card, top to bottom

1. The Canadian flag and the borough picker, as quiet text.
2. The answer: plows, time to clear every street, cost.
3. One sentence: what that answer is, and what one more plow would buy.
4. Deadline pills; the active one is red.
5. Fleet bars, 1 to 12 plows: time to clear against a dashed deadline line, cost on the right. The chosen fleet is red, fleets past the deadline are greyed. Each row is a button.
6. Priority and routing method.
7. The cost model, folded by default: per plow-day, per km, speed. Changing it recomputes every figure in the browser.

## Map

No tile layer: the street network draws the borough, and the legal boundary is a dashed ink outline. Streets still under snow are pale; each plow's route is drawn as far as it has driven, with a dot where the plow is. A faint maple leaf sits behind the map as a watermark (red at 6 %).

## Motion

One animation, started by the visitor: the replay of the night, 14 seconds from first plow out to last street clear (4 seconds when reduced motion is on). Nothing moves on its own.

## Words

Plain sentences in the user's terms: plows, streets, hours, dollars. Method names appear as the page names them: Chinese postman, districts (k-means), greedy, greedy by tier. The page says it is an academic project and not an official publication of the City of Montreal; it uses the Canadian flag and maple leaf, never a government logo or wordmark.
