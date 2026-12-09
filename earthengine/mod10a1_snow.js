// PasturePulse: daily MODIS snow cover (MOD10A1 v061) for each pasture, 2001-2025.
// Run in the Earth Engine Code Editor (code.earthengine.google.com), project pasturepulse-research.
// Then Tasks -> RUN, download the CSV from Google Drive and save it as data/mod10a1_snow.csv.
// Boxes match fetch.py (ORNL kmAboveBelow/kmLeftRight = 1, about 2 km x 2 km).
var pastures = ee.FeatureCollection([
  ee.Feature(ee.Geometry.Point([75.3260, 36.4366]).buffer(1000).bounds(), {id: 'lower'}),
  ee.Feature(ee.Geometry.Point([75.6875, 36.4333]).buffer(1000).bounds(), {id: 'upper_a'}),
  ee.Feature(ee.Geometry.Point([75.5400, 36.4700]).buffer(1000).bounds(), {id: 'upper_b'})
]);

var col = ee.ImageCollection('MODIS/061/MOD10A1')
  .filterDate('2001-01-01', '2026-01-01')
  .select('NDSI_Snow_Cover');

// NDSI_Snow_Cover 0-100 = valid observation; masked or >100 = cloud, night, missing.
// valid = share of the box with a clear observation; snow = share with NDSI snow cover >= 40 (NDSI >= 0.4).
var daily = col.map(function (img) {
  var s = img.unmask(255);
  var valid = s.lte(100).rename('valid');
  var snow = s.gte(40).and(s.lte(100)).rename('snow');
  var stats = valid.addBands(snow).toFloat()
    .reduceRegions({collection: pastures, reducer: ee.Reducer.mean(), scale: 463.313});
  return stats.map(function (f) { return f.set('date', img.date().format('YYYY-MM-dd')); });
}).flatten();

print('Rows (about 27,000):', daily.size());
Map.addLayer(pastures, {color: 'red'}, 'pasture boxes');
Map.centerObject(pastures, 11);

Export.table.toDrive({
  collection: daily,
  description: 'pasturepulse_mod10a1_snow',
  fileFormat: 'CSV',
  selectors: ['id', 'date', 'valid', 'snow']
});
