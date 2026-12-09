// PasturePulse v2: NDVI (MOD13Q1) and daily snow (MOD10A1) for each ~2 km box, 2001-2025.
// Run in the Earth Engine Code Editor, then Tasks -> RUN both exports. Download the two CSVs
// from Google Drive into data/ as ee_v2_ndvi.csv and ee_v2_snow.csv, then run: python import_ee.py
var sites = ee.FeatureCollection([
  ee.Feature(ee.Geometry.Point([75.30465, 36.43904]).buffer(1000).bounds(), {id: 'lower'}),    // village fields, 3174 m
  ee.Feature(ee.Geometry.Point([75.66622, 36.45251]).buffer(1000).bounds(), {id: 'upper_a'}),  // Shuwerth north, 4681 m
  ee.Feature(ee.Geometry.Point([75.68643, 36.43230]).buffer(1000).bounds(), {id: 'upper_b'}),  // Shuwerth pass area, 4725 m
  ee.Feature(ee.Geometry.Point([75.54000, 36.47000]).buffer(1000).bounds(), {id: 'bare'})      // gravel terrace: calibration control
]);

// 16-day NDVI. SummaryQA: 0 good, 1 marginal, 2 snow/ice, 3 cloudy.
var ndvi = ee.ImageCollection('MODIS/061/MOD13Q1').filterDate('2001-01-01', '2026-01-01').map(function (img) {
  var qa = img.select('SummaryQA').unmask(3);
  var good = qa.lte(1);
  var bands = img.select('NDVI').multiply(0.0001).updateMask(good).rename('ndvi')
    .addBands(good.rename('good_share').toFloat())
    .addBands(qa.eq(2).rename('snow_fraction').toFloat())
    .addBands(qa.eq(3).rename('cloud_fraction').toFloat());
  var st = bands.reduceRegions({collection: sites, reducer: ee.Reducer.mean().combine(ee.Reducer.median(), null, true), scale: 231.656});
  return st.map(function (f) { return f.set('date', img.date().format('YYYY-MM-dd')); });
}).flatten();

// Daily snow. NDSI_Snow_Cover 0-100 valid; snow = NDSI snow cover >= 40 (NDSI >= 0.4).
var snow = ee.ImageCollection('MODIS/061/MOD10A1').filterDate('2001-01-01', '2026-01-01').select('NDSI_Snow_Cover').map(function (img) {
  var s = img.unmask(255);
  var st = s.lte(100).rename('valid').addBands(s.gte(40).and(s.lte(100)).rename('snow')).toFloat()
    .reduceRegions({collection: sites, reducer: ee.Reducer.mean(), scale: 463.313});
  return st.map(function (f) { return f.set('date', img.date().format('YYYY-MM-dd')); });
}).flatten();

print('NDVI rows (about 2,300):', ndvi.size());
Map.addLayer(sites, {color: 'blue'}, 'sites');
Map.centerObject(sites, 10);
Export.table.toDrive({collection: ndvi, description: 'pasturepulse_v2_ndvi', fileFormat: 'CSV',
  selectors: ['id', 'date', 'ndvi_mean', 'ndvi_median', 'good_share_mean', 'snow_fraction_mean', 'cloud_fraction_mean']});
Export.table.toDrive({collection: snow, description: 'pasturepulse_v2_snow', fileFormat: 'CSV',
  selectors: ['id', 'date', 'valid', 'snow']});
