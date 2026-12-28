// Private GTK3 extension for fleur-squeekboard.service (Squeekboard 1.43).
// Minimal GTK3 ABI declarations for a standalone tcc -nostdlib build.
typedef void *Ptr;
typedef struct {
    int type;
    Ptr window;
    signed char send_event;
    unsigned time;
    double x, y;
    double *axes;
    unsigned state, button; // button occupies padding for touch events on arm64
    Ptr sequence;
} Touch;
enum { BEGIN=37, UPDATE, END, CANCEL };
extern Ptr dlsym(Ptr, const char *);
extern int strcmp(const char *,const char *);
extern const char *g_type_name_from_instance(Ptr);
extern unsigned long g_signal_connect_data(Ptr,const char *,Ptr,Ptr,Ptr,int);
extern void g_signal_emit_by_name(Ptr,const char *,...);
extern Ptr g_object_get_data(Ptr,const char *);
extern void g_object_set_data(Ptr,const char *,Ptr);
extern int gtk_style_context_has_class(Ptr,const char *);
extern void cairo_user_to_device(Ptr,double *,double *);
extern Ptr gdk_event_copy(Ptr);
extern void gdk_event_free(Ptr);
extern void g_print(const char *,...);
#define NEXT ((Ptr)-1L)

typedef struct { double x,y,w,h; int lang; } Rect;
static Rect space, key;
static double left,top,right_edge,bottom_edge;
static int compact;
static Ptr canvas, keyboard;
static double ox,oy,sx,sy;
static Touch *pending;
static int replay, swiped, pointer, initial_lang;

static void clear_touch(void) {
    if (pending) gdk_event_free(pending);
    pending=0;
    swiped=0;
}
static void unmap(Ptr widget,Ptr unused) {
    if (keyboard==widget) {
        clear_touch();
        keyboard=canvas=0;
        space.lang=key.lang=0;
    }
}
static int drawing(Ptr widget,Ptr cr,Ptr unused) {
    if (keyboard!=widget) clear_touch();
    keyboard=widget;
    canvas=cr;
    space.lang=key.lang=0;
    ox=oy=0;
    sx=sy=1;
    cairo_user_to_device(cr,&ox,&oy);
    cairo_user_to_device(cr,&sx,&sy);
    sx-=ox;
    sy-=oy;
    return 0;
}

// Match the actual rendered outlines, so numeric, terminal and other
// layouts without both controls retain normal touch handling.
void gtk_render_background(Ptr ctx,Ptr cr,double x,double y,double w,double h) {
    static void (*render)(Ptr,Ptr,double,double,double,double);
    if (!render) render=dlsym(NEXT,"gtk_render_background");
    render(ctx,cr,x,y,w,h);
    if (cr!=canvas || sx<=0 || sy<=0) return;
    // Store the visible key bounds before Squeekboard un-stretches text.
    left=x; top=y; right_edge=x+w; bottom_edge=y+h;
    cairo_user_to_device(cr,&left,&top);
    cairo_user_to_device(cr,&right_edge,&bottom_edge);
    compact=gtk_style_context_has_class(ctx,"toolbar") ||
            gtk_style_context_has_class(ctx,"command");
    Rect *r;
    int lang;
    if (gtk_style_context_has_class(ctx,"ru_space")) { r=&space; lang=1; }
    else if (gtk_style_context_has_class(ctx,"ru_switch")) { r=&key; lang=1; }
    else if (gtk_style_context_has_class(ctx,"us_space")) { r=&space; lang=2; }
    else if (gtk_style_context_has_class(ctx,"us_switch")) { r=&key; lang=2; }
    else return;
    double right=x+w, bottom=y+h;
    cairo_user_to_device(cr,&x,&y);
    cairo_user_to_device(cr,&right,&bottom);
    r->x=(x-ox)/sx;
    r->y=(y-oy)/sy;
    r->w=(right-x)/sx;
    r->h=(bottom-y)/sy;
    r->lang=lang;
}

typedef struct { int x,y,w,h; } Box;
extern void pango_layout_set_width(Ptr,int);
extern void pango_layout_get_extents(Ptr,Box *,Box *);
extern void cairo_device_to_user(Ptr,double *,double *);
extern void cairo_save(Ptr);
extern void cairo_restore(Ptr);
extern void cairo_translate(Ptr,double,double);
extern void cairo_scale(Ptr,double,double);
extern void cairo_move_to(Ptr,double,double);

void pango_cairo_show_layout(Ptr cr,Ptr layout) {
    static void (*show)(Ptr,Ptr);
    if (!show) show=dlsym(NEXT,"pango_cairo_show_layout");
    if (cr!=canvas) { show(cr,layout); return; }
    double x=left,y=top,r=right_edge,b=bottom_edge;
    cairo_device_to_user(cr,&x,&y);
    cairo_device_to_user(cr,&r,&b);
    if (r<=x || b<=y) { show(cr,layout); return; }
    // Each key gets a fresh layout. Measure the whole label without wrapping.
    pango_layout_set_width(layout,-1);
    Box ink,logical;
    pango_layout_get_extents(layout,&ink,&logical);
    if (!ink.w || !ink.h) return;
    double scale=compact ? 0.77 : 1.0;
    double fit_x=(r-x)*0.86*1024/ink.w, fit_y=(b-y)*0.77*1024/ink.h;
    if (scale>fit_x) scale=fit_x;
    if (scale>fit_y) scale=fit_y;
    // Keep a common baseline for ordinary letters when it fits.
    double cy=(logical.y+logical.h/2.0);
    if (compact || (cy-ink.y)*scale>(b-y)*460 ||
        (ink.y+ink.h-cy)*scale>(b-y)*460) cy=ink.y+ink.h/2.0;
    cairo_save(cr);
    cairo_translate(cr,(x+r)/2,(y+b)/2);
    cairo_scale(cr,scale,scale);
    cairo_move_to(cr,-(ink.x+ink.w/2.0)/1024,-cy/1024);
    show(cr,layout);
    cairo_restore(cr);
#ifdef SELFTEST
    static int samples;
    if (compact && samples++<10)
        g_print("Label width %d/%d height %d/%d\n",(int)(ink.w*scale/1024),
                (int)(r-x),(int)(ink.h*scale/1024),(int)(b-y));
#endif
}

static double magnitude(double x) { return x<0 ? -x : x; }
static int vertical(double dx,double dy,double height) {
    double threshold=height*0.27;
    if (threshold<10) threshold=10;
    if (threshold>15) threshold=15;
    return magnitude(dy)>=threshold && magnitude(dy)>magnitude(dx);
}

static void press(Ptr widget,Rect target,unsigned time,int finish) {
    Touch *copy=gdk_event_copy(pending);
    copy->x=target.x+target.w/2;
    copy->y=target.y+target.h/2;
    copy->time=time;
    int handled=0;
    replay=1;
    g_signal_emit_by_name(widget,pointer?"button-press-event":"touch-event",copy,&handled);
    if (finish) {
        copy->type=pointer?7:END;
        g_signal_emit_by_name(widget,pointer?"button-release-event":"touch-event",copy,&handled);
    }
    replay=0;
    gdk_event_free(copy);
}

static int touch(Ptr widget,Touch *e,Ptr unused) {
    if (replay || widget!=keyboard) return 0;
    int mouse=e->type<BEGIN;
    if (mouse && e->type!=3 && (e->button!=1 || (e->type!=4 && e->type!=7))) return 0;
    if (e->type==BEGIN || e->type==4) {
        clear_touch();
        if (!space.lang || space.lang!=key.lang ||
            e->x<space.x-2 || e->x>space.x+space.w+2 ||
            e->y<space.y-2 || e->y>space.y+space.h+2) return 0;
        pointer=mouse;
        initial_lang=space.lang;
        pending=gdk_event_copy(e);
        return 1;
    }
    if (!pending || mouse!=pointer || (!mouse && pending->sequence!=e->sequence)) return 0;
    int end=e->type==END || e->type==7;
    if (e->type==CANCEL || swiped || initial_lang!=space.lang || initial_lang!=key.lang) {
        if (end || e->type==CANCEL) clear_touch();
        return 1;
    }
    // Switch before the finger leaves the bottom edge of the display.
    if (vertical(e->x-pending->x,e->y-pending->y,space.h)) {
        swiped=1;
        press(widget,key,e->time,1);
        if (end) clear_touch();
        return 1;
    }
    if (!end) return 1;
    press(widget,space,e->time,0);
    clear_touch();
    return 0;
}

#ifdef SELFTEST
#include "fleur-swipe-test.h"
#endif
static int drawn(Ptr widget,Ptr cr,Ptr unused) {
    canvas=0;
    static int ready;
    if (space.lang && space.lang==key.lang && !ready) {
        ready=1;
        g_print("Fleur: vertical space swipe ready\n");
#ifdef SELFTEST
        start_test(widget);
#endif
    }
    return 0;
}

void gtk_widget_set_events(Ptr widget,int mask) {
    static void (*original)(Ptr,int);
    if (!original) original=dlsym(NEXT,"gtk_widget_set_events");
    original(widget,mask);
    if (strcmp(g_type_name_from_instance(widget),"EekGtkKeyboard") ||
        g_object_get_data(widget,"fleur-swipe")) return;
    g_object_set_data(widget,"fleur-swipe",(Ptr)1);
    g_signal_connect_data(widget,"draw",drawing,0,0,0);
    g_signal_connect_data(widget,"draw",drawn,0,0,1);
    g_signal_connect_data(widget,"touch-event",touch,0,0,0);
    g_signal_connect_data(widget,"button-press-event",touch,0,0,0);
    g_signal_connect_data(widget,"motion-notify-event",touch,0,0,0);
    g_signal_connect_data(widget,"button-release-event",touch,0,0,0);
    g_signal_connect_data(widget,"unmap",unmap,0,0,0);
}
