activeText { text:t='空战编队与僚机设置'; caption:t='yes'; margin-top:t='3@blockInterval' }
tdiv {
  margin-top:t='@blockInterval'
  textareaNoTab { width:t='0.22@sf'; text:t='空战编队接管' }
  ComboBox { id:t='offline_wingman_enabled'; width:t='0.3@sf'
    option { optiontext { text:t='关闭' } }
    option { optiontext { text:t='开启' } }
  }
}
tdiv {
  margin-top:t='@blockInterval'
  textareaNoTab { width:t='0.22@sf'; text:t='僚机机型匹配' }
  ComboBox { id:t='offline_wingman_roster_match'; width:t='0.3@sf'
    option { optiontext { text:t='完全同款战机' } }
    option { optiontext { text:t='同机族同类' } }
    option { optiontext { text:t='原版随机' } }
  }
}
tdiv {
  margin-top:t='@blockInterval'
  textareaNoTab { width:t='0.22@sf'; text:t='默认编队队形' }
  ComboBox { id:t='offline_wingman_default_formation'; width:t='0.3@sf'
    option { optiontext { text:t='指尖四机编队' } }
    option { optiontext { text:t='楔形编队' } }
    option { optiontext { text:t='右梯队' } }
    option { optiontext { text:t='纵队跟进' } }
    option { optiontext { text:t='宽散开警戒' } }
  }
}
tdiv {
  margin-top:t='@blockInterval'
  textareaNoTab { width:t='0.22@sf'; text:t='默认编队间距' }
  ComboBox { id:t='offline_wingman_spacing'; width:t='0.3@sf'
    option { optiontext { text:t='紧凑 0.7x' } }
    option { optiontext { text:t='标准 1.0x' } }
    option { optiontext { text:t='宽松 1.4x' } }
  }
}
tdiv {
  margin-top:t='@blockInterval'
  textareaNoTab { width:t='0.22@sf'; text:t='敌机进攻玩家欲望' }
  ComboBox { id:t='offline_wingman_enemy_aggro'; width:t='0.3@sf'
    option { optiontext { text:t='原版（关闭）' } }
    option { optiontext { text:t='积极（局部优先）' } }
    option { optiontext { text:t='猎杀（大范围追击）' } }
    option { optiontext { text:t='王牌围剿（全图锁猎）' } }
  }
}
tdiv {
  margin-top:t='@blockInterval'
  textareaNoTab { width:t='0.22@sf'; text:t='同时追击玩家上限' }
  ComboBox { id:t='offline_wingman_enemy_max_chasers'; width:t='0.3@sf'
    option { optiontext { text:t='1 架' } }
    option { optiontext { text:t='2 架' } }
    option { optiontext { text:t='3 架' } }
    option { optiontext { text:t='4 架' } }
    option { optiontext { text:t='6 架' } }
    option { optiontext { text:t='不限' } }
  }
}
Button_text { text:t='保存空战编队设置'; _on_click:t='onOfflineSaveWingmanSettings'; margin-top:t='@blockInterval' }
textareaNoTab { id:t='offline_wingman_status'; text:t='' }
