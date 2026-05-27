module.exports = function BatchControlCtrl($scope, $sce, $window, $location, $routeParams) {
  var host = $window.location.hostname || '127.0.0.1'

  function notifyIframeActive(serial) {
    if (!serial) {
      return
    }
    var iframe = document.querySelector('.batch-control-iframe')
    if (iframe && iframe.contentWindow) {
      iframe.contentWindow.postMessage({
        type: 'androidfarm:active-serial',
        serial: serial
      }, '*')
    }
  }

  var messageListener = function(event) {
    if (!event.data) {
      return
    }

    if (event.data.type === 'androidfarm:control-device' && event.data.serial) {
      $scope.$applyAsync(function() {
        $location.path('/control/' + event.data.serial)
      })
      return
    }

    if (event.data.type === 'androidfarm:request-active') {
      notifyIframeActive($routeParams.serial)
    }
  }

  $scope.batchControlUrl = $sce.trustAsResourceUrl(
    $window.location.protocol + '//' + host + ':7210/?active=' +
      encodeURIComponent($routeParams.serial || '')
  )

  $scope.$watch(function() {
    return $routeParams.serial
  }, function(serial) {
    notifyIframeActive(serial)
  })

  $window.addEventListener('message', messageListener, false)

  $scope.$on('$destroy', function() {
    $window.removeEventListener('message', messageListener, false)
  })
}
