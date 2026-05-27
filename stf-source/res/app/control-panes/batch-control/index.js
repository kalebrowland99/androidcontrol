require('./batch-control.scss')

module.exports = angular.module('stf.batch-control', [])
  .run(['$templateCache', function($templateCache) {
    $templateCache.put(
      'control-panes/batch-control/batch-control.pug'
      , require('./batch-control.pug')
    )
  }])
  .controller('BatchControlCtrl', require('./batch-control-controller'))
