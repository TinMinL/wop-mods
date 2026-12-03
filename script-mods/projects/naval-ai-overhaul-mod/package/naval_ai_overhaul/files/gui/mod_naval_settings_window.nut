from "%scripts/baseGuiHandlerWT.nut" import BaseGuiHandlerWT
from "%scripts/baseGuiHandlerManagerWT.nut" import loadHandler
from "%scripts/sqDagui/framework/gui_handlers.nut" import register_gui_handler
from "%scripts/sqDagui/framework/handlerType.nut" import handlerType

let settings = require("%scripts/offline/mod_naval_settings.nut")

let WorkshopNavalSettings = class (BaseGuiHandlerWT) {
  wndType = handlerType.MODAL
  sceneTplName = "%gui/offline/mod_naval_settings_window.tpl"
  getSceneTplView = @() {}

  initScreen = @() settings.fill(this)
  onOfflineNavalDifficulty = @() settings.update(this)
  onOfflineSaveNavalDifficulty = @() settings.save(this)
}

register_gui_handler("WorkshopNavalSettings", WorkshopNavalSettings)
return { open = @() loadHandler(WorkshopNavalSettings) }
