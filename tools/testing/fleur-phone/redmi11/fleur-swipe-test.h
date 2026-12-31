extern Ptr gdk_event_new(int);
extern int g_timeout_add(unsigned,int (*)(Ptr),Ptr);
static int test_step(Ptr widget) {
    static int n,first;
    if (widget!=keyboard || !space.lang || space.lang!=key.lang) return 0;
    if (!n) first=space.lang;
    g_print("Fleur test %d language %d space %d,%d switch %d,%d\n",
            n,space.lang,(int)space.x,(int)space.y,(int)key.x,(int)key.y);
    if (space.lang!=(n==1 ? 3-first : first)) return 0;
    if (n==2) { g_print("Fleur swipe test passed\n"); return 0; }
    for (int i=0;i<3;i++) {
        Touch *e=gdk_event_new(BEGIN+i);
        e->x=space.x+space.w/2+(i==1 ? 4 : 0);
        e->y=space.y+space.h/2+(i==1 ? (n ? 16 : -18) : 0);
        e->sequence=&n;
        int handled=0;
        g_signal_emit_by_name(widget,"touch-event",e,&handled);
        gdk_event_free(e);
    }
    n++;
    return 1;
}
static void start_test(Ptr widget) { g_timeout_add(350,test_step,widget); }
