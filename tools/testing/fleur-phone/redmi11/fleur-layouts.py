"""Build bilingual Squeekboard layouts for portrait and landscape."""
import json
from pathlib import Path


def layout(first, wide):
    outlines, views, buttons = {}, {}, {}
    height = 42 if wide else 52
    for lang in ('ru', 'us'):
        ru = lang == 'ru'
        unit = (537.6 if wide else 356.57) / (11 if ru else 10)
        prefix = lang + '_'
        base = 'base' if first == lang else lang
        other = 'base' if first != lang else ('us' if ru else 'ru')
        shift, back, menu, switch, space, enter, digits, letters, symbols, dot = [
            prefix + key for key in 'shift back menu switch space enter digits letters symbols dot'.split()]

        def button(name, width, **props):
            outlines[name] = dict(width=round(unit * width, 4), height=height)
            buttons[name] = dict(outline=name, **props)

        button(shift, 1 if ru else 1.5, icon='key-shift',
               action=dict(locking=dict(lock_view=prefix+'upper', unlock_view=base)))
        button(back, 1 if ru else 1.5, icon='edit-clear-symbolic', action='erase')
        button(menu, 1.25, icon='keyboard-mode-symbolic', action='show_prefs')
        button(switch, 1.25, label='EN' if ru else 'РУ', action=dict(set_view=other))
        button(space, 2.75 if ru else 4, text=' ')
        button(enter, 2 if ru else 1.75, icon='key-enter', keysym='Return')
        button(digits, 2 if ru else 1.75, label='123', action=dict(set_view=prefix+'numbers'))
        button(letters, 2 if ru else 1.75, label='АБВ' if ru else 'ABC', action=dict(set_view=base))
        button(symbols, 2 if ru else 1.5, label='*/=', action=dict(set_view=prefix+'symbols'))
        button(dot, 1 if ru else 1.25, text='.')
        rows = ['йцукенгшщзх','фывапролджэ','ячсмитьбю'] if ru else ['qwertyuiop','asdfghjkl','zxcvbnm']
        for upper in (False, True):
            a,b,c = [' '.join(row.upper() if upper else row) for row in rows]
            bottom = [digits, switch, space, dot, enter]
            if ru:
                bottom = [digits, 'Ё' if upper else 'ё', switch, space, 'Ъ' if upper else 'ъ', ',' if upper else dot, enter]
            views[prefix+'upper' if upper else base] = [a,b,f'{shift} {c} {back}', ' '.join(bottom)]
            for key in (a+' '+b+' '+c).split():
                button(key, 1, text=key)
        pad = prefix+'pad'
        button(pad, 4.75 if ru else 4, text=' ')
        footer = f'{letters} {menu} {pad} {dot} {enter}'
        toggle = prefix+'toggle'
        button(toggle, 2 if ru else 1.5, label='123', action=dict(set_view=prefix+'numbers'))
        erase = prefix+'erase'
        button(erase, 2 if ru else 1.5, icon='edit-clear-symbolic', action='erase')
        views[prefix+'numbers'] = ['1 2 3 4 5 6 7 8 9 0'+(' ²' if ru else ''),
            '@ # $ % & - _ + ( )'+(' ³' if ru else ''), f"""{symbols} , " ' : ; ! ? {erase}""", footer]
        views[prefix+'symbols'] = ['~ ` | · √ π τ ÷ × ¶'+(' ²' if ru else ''),
            '© ® £ € ¥ ^ ° * { }'+(' ³' if ru else ''), fr'{toggle} \ / < > = [ ] {erase}', footer]
    outlines['default'] = dict(width=round((537.6 if wide else 356.57)/11,4), height=height)
    width = 537.6 if wide else 356.57
    outlines['toolbar'] = dict(width=width/10, height=30 if wide else 35)
    outlines['command'] = dict(width=width/6, height=height)
    for key, mod in [('Ctrl','Control'), ('Alt','Alt'), ('Shift','Shift')]:
        buttons[key] = dict(outline='toolbar', label=key, modifier=mod)
    for key, sym in [('Esc','Escape'), ('Tab','Tab'), ('←','Left'), ('↑','Up'),
                     ('↓','Down'), ('→','Right')]:
        buttons[key] = dict(outline='toolbar', label=key, keysym=sym)
    for key in ['F'+str(i) for i in range(1,13)] + ['Home','End','Insert','Menu','Pause','Break']:
        buttons[key] = dict(outline='command', keysym=key, label=key)
    for key, sym in [('PgUp','Page_Up'), ('PgDn','Page_Down'), ('Del','Delete')]:
        buttons[key] = dict(outline='command', keysym=sym, label=key)
    buttons['settings'] = dict(outline='command', icon='keyboard-mode-symbolic', action='show_prefs')
    buttons['Enter'] = dict(outline='command', icon='key-enter', keysym='Return')
    for lang in ('ru','us'):
        base = 'base' if lang == first else lang
        actions, more, back = [lang+'_'+s for s in ('actions','more','return')]
        buttons[more] = dict(outline='toolbar', label='>_', action=dict(set_view=actions))
        buttons[back] = dict(outline='command', label='АБВ' if lang=='ru' else 'ABC',
                             action=dict(set_view=base))
        toolbar = 'Esc Tab Ctrl Alt Shift ← ↑ ↓ → '
        for view in (base, lang+'_upper', lang+'_numbers', lang+'_symbols'):
            views[view].insert(0, toolbar+more)
        close = lang+'_close'
        buttons[close] = dict(outline='toolbar', label='↩', action=dict(set_view=base))
        views[actions] = [toolbar+close, 'F1 F2 F3 F4 F5 F6', 'F7 F8 F9 F10 F11 F12',
                          'Home End PgUp PgDn Insert Del', f'{back} Menu Pause Break settings Enter']
    outlines['thin'] = dict(width=width/20, height=height)
    for key in ('-','/','|','.'):
        buttons['thin'+key] = dict(outline='thin', text=key)
    for view, left, right in [('base' if first=='us' else 'us','.','-'), ('us_upper','/','|')]:
        views[view][2] = f'thin{left} {views[view][2]} thin{right}'
    return dict(outlines=outlines, views=views, buttons=buttons)


if __name__ == '__main__':
    dest = Path('fleur-layouts')
    dest.mkdir(exist_ok=True)
    (dest/'terminal').mkdir(exist_ok=True)
    for lang in ('ru','us'):
        for wide in (False, True):
            data = layout(lang, wide)
            path = dest / (lang + ('_wide' if wide else '') + '.yaml')
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n')
            if lang == 'us':
                for source in ('ru','us'):
                    (dest/'terminal'/path.name.replace('us',source)).write_bytes(path.read_bytes())
