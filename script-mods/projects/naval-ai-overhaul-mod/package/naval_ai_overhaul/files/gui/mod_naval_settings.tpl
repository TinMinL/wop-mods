activeText { text:t='海战模式与战斗规则'; caption:t='yes'; margin-top:t='2@blockInterval' }
<<#choices>>
tdiv {
  textareaNoTab { width:t='0.22@sf'; text:t='<<label>>' }
  ComboBox { id:t='<<id>>'; width:t='0.3@sf'
    <<#options>>
    option { optiontext { text:t='<<label>>' } }
    <</options>>
  }
}
<</choices>>
activeText { text:t='海战 AI 难度'; caption:t='yes'; margin-top:t='3@blockInterval' }
<<#teams>>
tdiv {
  margin-top:t='@blockInterval'
  textareaNoTab { width:t='0.22@sf'; text:t='<<label>>难度' }
  ComboBox { id:t='offline_naval_<<side>>_preset'; width:t='0.3@sf'; on_select:t='onOfflineNavalDifficulty'
    option { optiontext { text:t='简单' } }
    option { optiontext { text:t='标准' } }
    option { optiontext { text:t='挑战' } }
    option { optiontext { text:t='专家' } }
    option { optiontext { text:t='硬核' } }
    option { optiontext { text:t='自定义' } }
    option { optiontext { text:t='噩梦' } }
  }
}
tdiv {
  id:t='offline_naval_<<side>>_custom'; width:t='pw'; flow:t='vertical'; display:t='hide'
  <<#fields>>
  tdiv {
    margin-top:t='@blockInterval'; width:t='pw'; height:t='1@buttonHeight'
    textareaNoTab { width:t='0.22@sf'; text:t='<<label>>' }
    tdiv {
      width:t='0.3@sf'; height:t='ph'
      slider {
        id:t='<<id>>'; width:t='pw'; height:t='ph'
        min:t='0'; max:t='100'; step:t='1'; value:t='50'
        on_change_value:t='onOfflineNavalDifficulty'
        focus_border{} tdiv{}
      }
    }
    textareaNoTab { id:t='<<id>>_value'; margin-left:t='@blockInterval' }
  }
  <</fields>>
}
<</teams>>
activeText { text:t='海战编制与出生'; caption:t='yes'; margin-top:t='2@blockInterval' }
tdiv {
  textareaNoTab { width:t='0.22@sf'; text:t='每队人数（含玩家）' }
  ComboBox { id:t='offline_naval_fleet_size'; width:t='0.3@sf'; on_select:t='onOfflineNavalDifficulty'
    option { optiontext { text:t='16v16' } }
    option { optiontext { text:t='20v20' } }
    option { optiontext { text:t='24v24' } }
    option { optiontext { text:t='自定义（2–28）' } }
    option { optiontext { text:t='跟随原版（关闭自定义人数）' } }
  }
}
tdiv {
  id:t='offline_naval_fleet_custom'; width:t='pw'; height:t='1@buttonHeight'; display:t='hide'
  textareaNoTab { width:t='0.22@sf'; text:t='自定义人数' }
  tdiv {
    width:t='0.3@sf'; height:t='ph'
    slider {
      id:t='offline_naval_fleet_count'; width:t='pw'; height:t='ph'
      min:t='2'; max:t='28'; step:t='1'; value:t='24'
      on_change_value:t='onOfflineNavalDifficulty'
      focus_border{} tdiv{}
    }
  }
  textareaNoTab { id:t='offline_naval_fleet_count_value'; margin-left:t='@blockInterval' }
}
textareaNoTab { text:t='需用新版工坊启用并应用更改。对局会按地图可用泊位缩减每队人数。' }
tdiv {
  margin-top:t='@blockInterval'
  textareaNoTab { width:t='0.22@sf'; text:t='玩家出生前进辅助（60% 初速）' }
  ComboBox { id:t='offline_naval_player_boost'; width:t='0.3@sf'
    option { optiontext { text:t='关闭' } }
    option { optiontext { text:t='开启' } }
  }
}
Button_text { text:t='保存海战设置'; _on_click:t='onOfflineSaveNavalDifficulty'; margin-top:t='@blockInterval' }
textareaNoTab { id:t='offline_naval_status'; text:t='' }
