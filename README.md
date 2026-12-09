# PasturePulse

**NASA Space Apps Challenge 2026 · Field Shift: Adapting Farms with NASA Data · GIKI Topi Local Event**

PasturePulse is a grazing-rotation decision-support tool for yak herders in Shimshal, Gilgit-Baltistan, Pakistan. It compares three rotation strategies with 25 years of NASA satellite and climate data, then turns the chosen strategy into one-segment SMS advice in Roman Urdu, because most high pastures have no internet. It supports, and does not replace, herders' own judgment.

## What it does

1. **Compares three rotation strategies** (2001–2025), each with its rule, why it is suggested, evidence, benefits, information gaps and risks for local review:
   1. Existing calendar (fixed move dates)
   2. Climate-timed moves (follow each year's snowmelt and green-up)
   3. Climate-timed + rest-rotation (graze the upper block with better cover, rest the other)
2. **Ranks them for the herder's goal** (right timing, less heat stress, protect pasture cover, least effort) with the weights shown on screen.
3. **Computes three daily signals**, each Green / Amber / Red / No data, with the inputs, threshold and source behind it:
   - Heat stress: yak Temperature-Humidity Index (THI) above 52 (Krishnan et al. 2009)
   - Forage condition: Vegetation Condition Index (VCI) against earlier years only
   - Migration readiness: upper pasture snow-free, greening, and not past its usual peak
4. **Writes the SMS** the herder would receive. The message matches the exact cause, depends on where the herd is, and is never sent when data is missing or stale.

## NASA data used

| Data | Used for | Access |
|---|---|---|
| NASA POWER daily point data (T2M, RH2M; MERRA-2 based) | Air temperature and humidity for the yak THI | power.larc.nasa.gov API |
| MODIS MOD13Q1 v061 (250 m, 16-day) NDVI | Forage condition, green-up and peak timing | ORNL DAAC MODIS web service |
| MODIS MOD13Q1 pixel reliability band (value 2 = snow/ice) | Pasture-scale snow cover | ORNL DAAC MODIS web service |

## Method notes

- **Yak THI** = 0.8 × Ta + (RH/100) × (Ta − 14.3) + 46.4; heat stress above 52 (Krishnan et al. 2009, *Indian J. Anim. Sci.* 79(8): 788–790).
- **Elevation correction:** NASA POWER grid temperature is moved to pasture elevation with a −6.5 °C/km lapse rate; humidity is recomputed holding vapour pressure constant.
- **No look-ahead:** every baseline (VCI min/max, heat percentiles, seasonal curves) uses only years before the year being evaluated.
- **Trends:** Sen's slope with a Mann-Kendall significance test.
- Thresholds marked "team default" are our starting choices, shown on screen, and need local validation.

## Results on real data (dev branch, December 2026)

![Hero chart](docs/hero_chart.png)

**Data.** NASA POWER daily weather (2001–2025); MODIS MOD13Q1 NDVI (575 16-day composites per site) and MODIS MOD10A1 daily snow cover (9,075 days per site), both through Google Earth Engine, for ~2 km boxes in Shimshal.

**Sites, chosen by satellite, not by eye** (`earthengine/find_sites.js`): the greenest 2 km box (June–August mean NDVI 2001–2025, slope under 20°) near the village (3,174 m), on the Shuwerth plateau (block A, 4,681 m) and at least 3 km from A (block B, 4,725 m). A known gravel terrace is kept as a bare-ground control. These are satellite candidates; herders still need to confirm them.

1. **Calibration passes.** The bare-ground control has a summer NDVI of 0.09 and fails the pasture test (0.15). The village fields (0.23), block A (0.31) and block B (0.21) pass. Daily snow behaves as expected: the plateau is 89–94% snow-covered in April and 12–15% in June; the village is under 1% from April on.
2. **The traditional calendar is well timed.** Block A was ready (snow gone and greening) on a median of 10 June (range 9 May to 7 July) and peaked on a median of 12 July. A fixed 30 June move fell inside that window (±8 days, half a composite) in **25 of 25 years**. With other reasonable box choices the figure is 23–24 of 25 (92–96%). The satellite does not show a timing problem.
3. **Climate timing is not more accurate, only earlier.** The climate-timed rule (including its real 16-day data delay) was also on time in 25 of 25 years. It would have moved the herd up about a week earlier on average, cutting days on the lower pasture with yak THI above 52 from 28 to 21 a year. But THI is above 52 on almost every summer day at the village, so this is a small comfort gain, not avoided danger.
4. **Rest-rotation shows no measurable benefit yet.** Low-cover seasons (VCI below 35): 1 of 20 when block A is always grazed, still 1 of 20 when the greener block is chosen each year. The two blocks are only 3 km apart and have good and bad years together (2009 was poor in both).
5. **Heat alerts are now rare.** The heat SMS fires only when THI is in the hottest 10% for the time of year for 3 days in a row: 6% of May–June days in 2015–2025, down from 16%.
6. **No significant trend.** Snow-off on block A: −3.1 days per decade (Mann-Kendall p = 0.61). Green-up and peak: no trend detectable at 16-day resolution.
7. **Results depend on where the box is.** Moving block A by 3 km changed the peak date by about two weeks. Mapped pasture boundaries and herders' own move dates are the next step.

8. **Herders' own map (first look).** Hameed et al. (2022, Fig. 2) show where Shimshal herders graze yaks. Digitised approximately from the figure (`earthengine/herder_areas_approx.js`, ~1 km error): spring yak areas lie north of the main valley (~36.45–36.52 N, 75.52–75.57 E, 36 km²); summer yak areas are a northern band (~36.48 N, 75.59 E, 71 km²) and a large zone east of Shimshal Pass (~36.40 N, 75.78 E, 109 km²). Block B overlaps the Pamir summer zone; block A sits in the green strip between the two summer zones; the "bare" control box overlaps the edge of the northern band. Averaged over the whole mapped areas, summer NDVI is only 0.07–0.12: the grass is in narrow strips within large areas of rock and scree. The authors' original polygons have been requested.

## Run it

```bash
pip install -r requirements.txt
python fetch.py          # downloads NASA data to data/ (10-30 minutes the first time; safe to re-run)
streamlit run app.py
pytest                   # unit tests
```

Before fetching, set real pasture coordinates in `config.py`.

## Limitations

- NASA POWER is about 0.5° resolution; the lapse correction reduces but does not remove that coarseness.
- MODIS 250 m pixels can mix pasture, rock and snow in narrow valleys; 16-day composites can lag real changes by up to two weeks.
- The yak THI limit comes from 30 yaks at one humid site in India. In Shimshal, THI is above 52 on almost every summer day, so the limit marks the season, not a danger day.
The upper sites share one NASA POWER grid cell (grid elevation 4,820 m); the village point sits in a neighbouring cell (4,491 m) whose weather has not been downloaded yet (run `python fetch.py --power-only`). Until then village weather comes from the upper cell, moved down 1,646 m (+10.7 °C). On a test day the two cells gave village temperatures 1.7 °C apart, which shows how coarse this weather is. No weather-station check yet.
The ~2 km boxes are the greenest satellite boxes, not mapped pasture boundaries or herder-confirmed blocks.
"Ready" combines independent daily snow-off with green-up from the same NDVI the climate-timed rule uses, so the timing test is only partly independent.
- Pasture coordinates, move dates and effort scores are team estimates until checked with herders.
- SMS sending is simulated in this prototype.

## Use of AI tools

The code in this repository was written during the hackathon (from 14 November 2026, 09:00 PKT) with the help of an AI assistant (Anthropic's Claude), which drafted the Python modules, tests and README under the team's direction. The team chose the method, thresholds and sources, reviewed the code and ran it on real NASA data. No AI-generated images, audio or video are used. No AI decides any alert: all alerts come from the rules in `rules.py`.

## References

- Krishnan G. et al. (2009). Modified temperature humidity index for yaks. *Indian Journal of Animal Sciences* 79(8): 788–790.
- Kogan F.N. (1995). Application of vegetation index and brightness temperature for drought detection. *Advances in Space Research* 15(11): 91–100.
- Wiener G., Han J., Long R. (2003). *The Yak*, 2nd ed. FAO.
- Pastoralism (2022), constraints of mountain pastures in Gilgit-Baltistan: https://pastoralismjournal.springeropen.com/articles/10.1186/s13570-022-00253-5
- NASA POWER: https://power.larc.nasa.gov · ORNL DAAC MODIS web service: https://modis.ornl.gov/data/modis_webservice.html

## Licence

MIT
