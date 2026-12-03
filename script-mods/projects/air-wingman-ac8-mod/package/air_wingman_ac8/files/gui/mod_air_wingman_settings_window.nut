from "%scripts/baseGuiHandlerWT.nut" import BaseGuiHandlerWT
from "%scripts/baseGuiHandlerManagerWT.nut" import loadHandler
from "%scripts/sqDagui/framework/gui_handlers.nut" import register_gui_handler
from "%scripts/sqDagui/framework/handlerType.nut" import handlerType

let settings = require("%scripts/offline/mod_air_wingman_settings.nut")

let WorkshopWingmanSettings = class (BaseGuiHandlerWT) {
  wndType = handlerType.MODAL
  sceneTplName = "%gui/offline/mod_air_wingman_settings_window.tpl"
  getSceneTplView = @() {}

  initScreen = @() settings.fill(this)
  onOfflineSaveWingmanSettings = @() settings.save(this)
}

register_gui_handler("WorkshopWingmanSettings", WorkshopWingmanSettings)
return { open = @() loadHandler(WorkshopWingmanSettings) }
