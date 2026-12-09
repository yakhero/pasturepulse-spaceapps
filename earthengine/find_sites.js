// PasturePulse: find the greenest 2 km grazing boxes (objective site selection).
// Summer (Jun-Aug) mean MODIS NDVI 2001-2025, averaged over a 2 km x 2 km box; slope < 20 deg.
var ndvi = ee.ImageCollection('MODIS/061/MOD13Q1').filterDate('2001-01-01', '2026-01-01')
  .filter(ee.Filter.calendarRange(6, 8, 'month')).select('NDVI').mean().multiply(0.0001);
var box = ndvi.reduceNeighborhood({reducer: ee.Reducer.mean(), kernel: ee.Kernel.square(1000, 'meters')});
var dem = ee.Image('USGS/SRTMGL1_003');
var slope = ee.Terrain.slope(dem);
var stack = box.rename('box').addBands(ndvi.rename('ndvi')).addBands(dem.rename('elev'))
  .addBands(slope.rename('slope')).addBands(ee.Image.pixelLonLat());
var shu = ee.Geometry.Point([75.6875, 36.4333]);   // Shimshal Pass (Wikipedia)
var vil = ee.Geometry.Point([75.3260, 36.4366]);   // Shimshal village (Wikipedia)

function best(region, mask, label) {
  var r = stack.updateMask(mask).reduceRegion({reducer: ee.Reducer.max(6), geometry: region, scale: 250, maxPixels: 1e9});
  print(label, ee.String.encodeJSON(ee.Dictionary({box_summer_ndvi: r.get('max'), pixel_ndvi: r.get('max1'),
    elevation_m: r.get('max2'), slope_deg: r.get('max3'), lon: r.get('max4'), lat: r.get('max5')})));
}
var gentle = slope.lt(20);
best(shu.buffer(9000), gentle.and(dem.gte(4300)).and(dem.lte(5000)), 'UPPER A (greenest within 9 km of the pass):');
var A = ee.Geometry.Point([75.66622, 36.45251]);
best(shu.buffer(9000).difference(A.buffer(3000)), gentle.and(dem.gte(4300)).and(dem.lte(5000)), 'UPPER B (at least 3 km from A):');
best(vil.buffer(3000), dem.lte(3400), 'LOWER (within 3 km of the village, below 3,400 m):');
Map.addLayer(ndvi, {min: 0, max: 0.35, palette: ['#d9c9a3', '#97BC62', '#2C5F2D']}, 'summer NDVI 2001-2025');
Map.centerObject(shu.buffer(15000), 11);
