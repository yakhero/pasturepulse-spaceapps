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
- The yak THI limit comes from 30 yaks at one humid site in India; dry Gilgit-Baltistan air may push THI above 52 on many summer days.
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
