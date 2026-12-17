# Live weather on Home

A live weather report sits at the top of the Home view, above the
greeting panels. It answers one question fast: what is it like outside
right now, and what should the owner plan around today?

## Location

Weather uses the owner's saved profile location. The location is
editable in Settings. Until the owner sets one, the default is Calabar.
Changing the location in Settings refreshes the report for the new
place. No location is tracked in the background, and no precise device
position is needed.

## What the report shows

- Current condition and temperature, with feels like temperature.
- Today's low and high.
- Rain chance, humidity and wind.
- UV index and air quality, where the source provides them.
- Sunrise and sunset times.
- Hourly outlook for the rest of the day.
- Five day outlook.
- Weather alerts, when the source issues them for the location.

Tapping the weather strip opens the full report. The strip stays short
so Home keeps its original shape.

## Source, refresh and stale data

The report names its source and the time it was last refreshed. It
refreshes on a schedule while the dashboard is in use, and the owner
can refresh it by hand. If a refresh fails, the last good report stays
on screen with a clear stale label and its age. The dashboard never
invents weather numbers. A missing field, such as air quality for a
small town, shows as unavailable rather than a guessed value.

## Honest limits

Weather is a forecast, not a promise. Alerts come from the source and
can lag local conditions. For safety decisions, follow local official
warnings first.
