// PasturePulse: herder-mapped Shimshal yak pastures, digitised from Hameed et al. 2022, Pastoralism 12:41, Fig. 2
// (areas mapped by herders on a Google Earth image, 2019). Digitised by eye from the published figure using its
// graticule labels (75 deg 18', 36', 54' E; 36 deg 36', 18' N). APPROXIMATE: expect ~1 km error.
// Replace with the authors' polygons if they share them.
// Pixel -> degrees, measured on the figure displayed at 0.62 scale:
//   lon = 75.30 + (x - 50) * 0.30 / 252      lat = 36.60 - (y - 73) * 0.30 / 249
function ll(p) { return [75.30 + (p[0] - 50) * 0.30 / 252, 36.60 - (p[1] - 73) * 0.30 / 249]; }
function poly(pts) { return ee.Geometry.Polygon([pts.map(ll)]); }

var areas = ee.FeatureCollection([
  ee.Feature(poly([[257,97],[280,100],[293,140],[290,173],[263,180],[273,147],[257,107]]), {id: 'spring_arc', season: 'spring'}),
  ee.Feature(poly([[213,190],[255,190],[255,207],[213,207]]), {id: 'spring_low', season: 'spring'}),
  ee.Feature(poly([[210,190],[240,173],[277,157],[353,143],[363,133],[370,140],[357,177],[320,190],[260,187],[243,203],[210,207]]), {id: 'summer_north', season: 'summer'}),
  ee.Feature(poly([[372,213],[393,205],[513,213],[547,227],[493,253],[467,303],[453,287],[413,250]]), {id: 'summer_pamir', season: 'summer'})
]);

var ndvi = ee.ImageCollection('MODIS/061/MOD13Q1').filterDate('2001-01-01', '2026-01-01')
  .filter(ee.Filter.calendarRange(6, 8, 'month')).select('NDVI').mean().multiply(0.0001);
var dem = ee.Image('USGS/SRTMGL1_003');
var stats = ndvi.rename('ndvi').addBands(dem.rename('elev')).reduceRegions({
  collection: areas, reducer: ee.Reducer.mean().combine(ee.Reducer.minMax(), null, true), scale: 250});
print('Herder-mapped yak areas:', ee.String.encodeJSON(stats.toList(10).map(function (f) { f = ee.Feature(f);
  return ee.Dictionary({id: f.get('id'), area_km2: f.geometry().area(100).divide(1e6), ndvi_mean: f.get('ndvi_mean'),
    elev_mean: f.get('elev_mean'), centroid: f.geometry().centroid(100).coordinates()}); })));
Map.addLayer(ndvi, {min: 0, max: 0.35, palette: ['#d9c9a3', '#97BC62', '#2C5F2D']}, 'summer NDVI');
Map.addLayer(areas.filter(ee.Filter.eq('season', 'spring')), {color: 'cyan'}, 'spring yak (herders)');
Map.addLayer(areas.filter(ee.Filter.eq('season', 'summer')), {color: 'magenta'}, 'summer yak (herders)');
Map.centerObject(areas, 10);
