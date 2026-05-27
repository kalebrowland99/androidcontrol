/**
 * Keep devices in portrait while in use. System settings alone are not enough;
 * apps (search, games) can still request landscape. STFService can freeze
 * rotation at the window-manager level when --lock-rotation is enabled.
 */

var Promise = require('bluebird')
var syrup = require('@devicefarmer/stf-syrup')

var logger = require('../../../util/logger')

module.exports = syrup.serial()
  .dependency(require('../support/adb'))
  .dependency(require('./group'))
  .dependency(require('./service'))
  .define(function(options, adb, group, service) {
    var log = logger.createLogger('device:plugins:portrait-lock')

    function isLandscape(rotation) {
      return rotation === 90 || rotation === 270
    }

    function applySettingsLock() {
      return adb.shell(options.serial,
        'settings put system accelerometer_rotation 0 && ' +
        'settings put system user_rotation 0 && ' +
        'settings put secure accelerometer_rotation 0 && ' +
        'settings put secure user_rotation 0 && ' +
        'settings put system lock_screen_allow_rotation 0'
      )
        .then(adb.util.readAll)
        .return(true)
    }

    function lockPortrait() {
      return service.freezeRotation(0)
        .catch(function(err) {
          log.warn('STF freezeRotation failed (%s), using settings', err.message)
          return applySettingsLock()
        })
        .catch(function(err) {
          log.warn('Settings portrait lock failed: %s', err.message)
        })
    }

    var correcting = false

    function correctLandscape(rotation) {
      if (!isLandscape(rotation) || correcting) {
        return
      }

      correcting = true
      log.info('Correcting landscape rotation (%d°) back to portrait', rotation)
      lockPortrait()
        .finally(function() {
          correcting = false
        })
    }

    group.on('join', function() {
      lockPortrait()
    })

    service.on('rotationChange', function(data) {
      correctLandscape(data.rotation)
    })

    return Promise.resolve({})
  })
