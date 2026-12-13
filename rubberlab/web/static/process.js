/**
 * Compatibility shim preserving process.js entrypoint -> RubberlabProcess2D.
 */
(function (global) {
  "use strict";
  global.RubberlabProcess = global.RubberlabProcess2D || {};
})(window);
