# Menu and motion

The dashboard menu is grouped so a long list of categories still reads at a
glance. Motion helps you see what changed. It never slows the work down.

## Grouped colour menu

Categories sit in five groups:

- Today: Home, Brief, Approvals, To-dos, Calendar and News.
- Life: Health, Habits, Goals, Family, Lists and Music.
- Money and papers: Money, Subscriptions and bills, and Documents.
- House: Smart Home and Home Lab.
- System: Settings.

Each category keeps its own colour in the menu, the view header and its
cards. The label and icon stay visible, so colour is never the only signal.
Badges show counts that need attention, such as open approvals or items due
soon. The menu order can still be rearranged by dragging, the order is saved
on the device, and a reset option restores the default. Keyboard focus is
visible, and every menu item works from the keyboard.

## Phone layout

On a phone the menu becomes bottom tabs for the places you open most, with a
drawer for the full grouped menu. Tabs stay within thumb reach. The drawer
slides in over the page, keeps the same groups, colours and badges, and
closes when you pick a category or tap outside it. Nothing is hidden behind
hover, because phones have no hover.

## Motion and effects

- Numbers roll to their new value when data changes, so a count going up or
  down is easy to spot.
- Panels enter with a short stagger, one after another, instead of all at
  once.
- A value that just changed flashes once, then settles.
- Buttons and cards give press feedback, so a tap feels answered.
- Tab changes and menu dragging move smoothly, with the dragged item lifted
  slightly while it moves.
- Motion runs at 200 to 300 milliseconds, ease out, using transform and
  opacity only. That keeps it cheap on phones.
- There is no scroll linked animation in work screens. Scrolling stays
  plain and predictable.
- Reduced motion is respected. With that setting on, rolling, staggering
  and flashing stop, and changes appear at once.

## Design sources

Before this build, these design sources were probed for patterns: MotionSites
(motionsites.ai), Publik Phigor gift page (publikphigor.com/gift), React Bits
(reactbits.dev), Watermelon UI (ui.watermelon.sh), Kokonut UI
(kokonutui.com), Apache ECharts (echarts.apache.org) and Anime.js
(animejs.com). Patterns were applied in clean room form. No code, images or
other assets were copied from any of them.

One limit to record: an Instagram reel shared as a design reference could not
be read, because Instagram put a signup wall in front of it. Nothing from
that reel is in the dashboard. If the owner wants that look, a screenshot or
a short description of the effect is enough to rebuild it from scratch.

## Honest limits

- The reference dashboard in this repo shows the same menu shape with
  labelled demo data. Live counts come from the hosted dashboard.
- Motion is decoration around real data. It never invents a number, and a
  failed refresh still shows the last good value with its time.
