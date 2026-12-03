root {
  blur {}
  blur_foreground {}
  frame {
    size:t='0.49@rw, 0.53@rh'
    pos:t='pw/2-w/2, ph/2-h/2'
    position:t='absolute'
    class:t='wnd'
    css-hier-invalidate:t='yes'

    frame_header {
      activeText { caption:t='yes'; text:t='空战编队设置' }
      Button_close { id:t='btn_back' }
    }

    tdiv {
      size:t='pw, fh'
      flow:t='vertical'
      overflow-y:t='auto'
      scrollbarShortcuts:t='yes'
      padding:t='2@blockInterval'
      tdiv { id:t='offline_wingman_settings'; width:t='pw'; flow:t='vertical' }
    }
  }
}
