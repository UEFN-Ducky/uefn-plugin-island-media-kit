"""Source presets store semantic Appearance colors for UI and native canvas rendering. Reference template offsets 155900-160700."""
from copy import deepcopy

VK = ['media','clips','markers','inPt','outPt','vMode','target','ga','exports','lanes','aspect','seqs','seqCur']
SK = ['clips','markers','inPt','outPt','vMode','target','ga','lanes','aspect']
CLIP0 = dict(speed=1, volume=1, muted=False, fadeIn=0, fadeOut=0, opacity=1,
             scale=1, x=0, y=0, rot=0, flip=False, fit='contain', exp=1, con=1,
             sat=1, temp=0, blend='source-over', effect='none', trans='none', transDur=.5,
             transOut='none', transOutDur=.5)
ASPECTS = {'16:9':[1280,720], '9:16':[720,1280], '1:1':[960,960], '4:5':[864,1080]}
EFFECTS = [['none','None',''],['flash','Flash','brightness(1.6)'],['pulse','Pulse','brightness(1.25)'],
 ['vhs','VHS','contrast(1.2) saturate(1.4)'],['vapor','Vaporwave','hue-rotate(280deg) saturate(1.6)'],
 ['chroma','Chromatic','saturate(2) contrast(1.1)'],['crash','Crash zoom','',1.3],['slow','Slow zoom','',1.12],
 ['bw','Black & white','grayscale(1)'],['blur','Blur','blur(2px)'],['filmic','Filmic','sepia(.3) contrast(1.15)'],
 ['glitch','Glitch','hue-rotate(-30deg) contrast(1.4)'],['shift','Color shift','hue-rotate(120deg)'],
 ['comic','Comic','contrast(1.8) saturate(1.8)'],['vignette','Vignette','brightness(.8)'],
 ['panLeft','Pan left','',1.1],['panRight','Pan right','',1.1],['panUp','Pan up','',1.1],['panDown','Pan down','',1.1],
 ['shake','Camera shake',''],['strobe','Strobe','brightness(1.5)'],['letterbox','Letterbox',''],['mirror','Mirror',''],
 ['pixelate','Pixelate',''],['glow','Glow','brightness(1.15)'],
 # Pro pack (Nov 2026): film grain, a focus pull at the start, a zoom punch on every beat.
 ['grain','Film grain',''],['blurIn','Focus in',''],['punch','Beat punch','',1.08]]
TRANS = [['none','None','⌀'],['cross','Crossfade','⇄'],['dipBlack','Dip to black','◐'],
 ['dipWhite','Dip to white','◑'],['wipe','Wipe','▤'],['wipeDown','Wipe down','▥'],['iris','Iris','◯'],
 ['slide','Slide','⇥'],['push','Push','⇉'],['zoom','Zoom in','⤢'],['pixelate','Pixelate','▦'],
 # Pro pack (Nov 2026): more wipes and slides, split, diagonal and clock reveals, whip pan,
 # zoom out, spin and a blur dissolve.
 ['wipeLeft','Wipe left','◧'],['wipeUp','Wipe up','⬒'],['split','Split','⇹'],['diagonal','Diagonal','◩'],
 ['clock','Clock','◔'],['slideRight','Slide right','⇤'],['slideUp','Slide up','⇡'],['slideDown','Slide down','⇣'],
 ['whip','Whip pan','➠'],['zoomOut','Zoom out','⤡'],['spin','Spin','↻'],['blurDissolve','Blur dissolve','◌']]
# Outros: how a clip leaves at its end (the last shot of a trailer, or into a gap).
OUTROS = [['none','None','⌀'],['cross','Fade out','⇄'],['dipBlack','Fade to black','◐'],
 ['dipWhite','Fade to white','◑'],['pixelate','Pixelate out','▦']]
FILTERS = [
 ['orig','Original',dict(exp=1,con=1,sat=1,temp=0)],
 ['vivid','Vivid',dict(exp=1.05,con=1.15,sat=1.45,temp=0)],
 ['warm','Golden hour',dict(exp=1.05,con=1.05,sat=1.15,temp=45)],
 ['cool','Night ops',dict(exp=.9,con=1.15,sat=.9,temp=-45)],
 ['punch','Punchy',dict(exp=1,con=1.35,sat=1.25,temp=5)],
 ['fade','Faded',dict(exp=1.1,con=.8,sat=.75,temp=10)],
 ['mono','Mono',dict(exp=1,con=1.2,sat=0,temp=0)],
 ['bright','Bright day',dict(exp=1.2,con=1,sat=1.1,temp=10)],
 ['cinema','Cinematic',dict(exp=.98,con=1.25,sat=.85,temp=-12)],
 ['bleach','Bleach bypass',dict(exp=1.05,con=1.35,sat=.45,temp=0)],
 ['noir','Noir',dict(exp=.95,con=1.45,sat=0,temp=0)],
 ['dream','Dream',dict(exp=1.12,con=.8,sat=1.25,temp=18)]]
# Preserve semantic Appearance tokens in persisted text; canvas resolves them at render time.
COLORS = ['var(--fg-inverse)','var(--bg)','var(--amber)','var(--red)','var(--green)','var(--blue)','var(--purple)']
TEXTP = [
 dict(id='title',name='Title',text='YOUR ISLAND',font='Geist',weight=900,size=96,color='var(--fg-inverse)',ty=.5),
 dict(id='bold',name='Bold outline',text='SKY RUSH',font='Bungee',weight=400,size=104,color='var(--amber)',outline=7,outlineColor='var(--blue)',ty=.5),
 dict(id='poster',name='Poster',text='DROP IN',font='Anton',weight=400,size=130,color='var(--fg-inverse)',ty=.45),
 dict(id='sub',name='Subtitle',text='Season 2 is live',font='Geist',weight=600,size=44,color='var(--fg-inverse)',ty=.82),
 dict(id='lower',name='Lower third',text='Speedrun route',font='Geist',weight=700,size=38,color='var(--fg-inverse)',bg='color-mix(in srgb, var(--bg) 75%, transparent)',align='left',ty=.8),
 dict(id='created',name='Created by',text='Created by You',font='Geist',weight=700,size=48,color='var(--fg-inverse)',ty=.85),
 dict(id='code',name='Island code',text='1234-5678-9012',font='Geist Mono',weight=500,size=52,color='var(--bg)',bg='var(--amber)',ty=.82),
 dict(id='neon',name='Neon',text='GAME ON',font='Bungee',weight=400,size=84,color='var(--green)',glow=True,ty=.5)]
FONTS = [['Geist','Geist'],['Bungee','Bungee'],['Anton','Anton'],['Geist Mono','Mono']]
BLENDS = [['source-over','Normal'],['multiply','Multiply'],['screen','Screen'],['overlay','Overlay'],
 ['lighten','Lighten'],['darken','Darken'],['difference','Difference'],['color-dodge','Color dodge']]
GA = ['No sexualized depictions of characters','No jump scares, dread or grotesque creatures',
 'No realistic pain reactions (crying out, collapsing)','No characters visibly hit or killed by gunfire/explosions','No blood of any kind']
GP = ['No text overlays, title or end slates','Music only from Licensed Music Box; no outside SFX or voice',
 'No exploits or unofficial content','Shows real gameplay incl. in-game UI']
HUES = [48,200,330,140,20,270]
CLIP_KEYS = set(CLIP0) | {'id','mediaId','track','start','in','out','kind','text','font','weight','size',
 'color','outline','outlineColor','bg','align','ty','glow','anim'}
def lanes0():
    return [dict(id='V1',main=True,hide=False,mute=False,lock=False)]
def sequence0(mode, number, ident):
    if mode not in ('trailer','gameplay'):
        raise ValueError('Invalid sequence mode')
    return dict(id=ident,name=('Gameplay ' if mode == 'gameplay' else 'Trailer ')+str(number),
                clips=[],markers=[],inPt=None,outPt=None,vMode=mode,target=30 if mode == 'gameplay' else 24,
                ga={},lanes=lanes0(),aspect='16:9')
# Source inspector slider limits; values below are stored units (UI percentages converted).
PROPERTY_RANGES = {
 'exp':[.5,1.5,.01], 'con':[.5,1.5,.01], 'sat':[0,2,.01], 'temp':[-100,100,1],
 'opacity':[0,1,.01], 'fadeIn':[0,3,.1], 'fadeOut':[0,3,.1], 'transDur':[.1,2,.05], 'transOutDur':[.1,3,.05],
 'speed':[.25,4,.05], 'volume':[0,1,.01], 'scale':[.25,3,.01], 'x':[-50,50,.5],
 'y':[-50,50,.5], 'rot':[-180,180,1], 'size':[16,220,1], 'outline':[0,16,1], 'ty':[.05,.95,.01]}
# What a typed (or an agent's) value may be: the real ends, past the sliders. ui/logic.js LIMITS is the same table.
PROPERTY_LIMITS = {
 'speed':[.05,100], 'volume':[0,10], 'scale':[.01,10], 'x':[-500,500], 'y':[-500,500], 'rot':[-3600,3600],
 'fadeIn':[0,600], 'fadeOut':[0,600], 'transDur':[.05,60], 'transOutDur':[.05,60], 'exp':[0,5], 'con':[0,5], 'sat':[0,8],
 'temp':[-250,250], 'opacity':[0,1], 'size':[4,2000], 'outline':[0,200], 'ty':[-1,2]}
SPEED_PRESETS = [.25,.5,1,1.5,2,4,8,16]
def presets():
    return deepcopy(dict(PROPERTY_LIMITS=PROPERTY_LIMITS,VK=VK,SK=SK,CLIP0=CLIP0,ASPECTS=ASPECTS,EFFECTS=EFFECTS,TRANS=TRANS,
                         FILTERS=FILTERS,OUTROS=OUTROS,TEXTP=TEXTP,FONTS=FONTS,BLENDS=BLENDS,COLORS=COLORS,GA=GA,GP=GP,HUES=HUES,PROPERTY_RANGES=PROPERTY_RANGES,SPEED_PRESETS=SPEED_PRESETS))
