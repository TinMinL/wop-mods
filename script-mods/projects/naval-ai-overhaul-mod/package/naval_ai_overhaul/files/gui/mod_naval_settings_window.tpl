root {
  blur {}
  blur_foreground {}
  frame {
    size:t='0.67@rw, 0.76@rh'
    pos:t='pw/2-w/2, ph/2-h/2'
    position:t='absolute'
    class:t='wnd'
    css-hier-invalidate:t='yes'

    frame_header {
      activeText { caption:t='yes'; text:t='海战设置' }
      Button_close { id:t='btn_back' }
    }

    tdiv {
      size:t='pw, fh'
      flow:t='vertical'
      overflow-y:t='auto'
      scrollbarShortcuts:t='yes'
      padding:t='2@blockInterval'
      tdiv { id:t='offline_naval_settings'; width:t='pw'; flow:t='vertical' }
    }
  }
}
