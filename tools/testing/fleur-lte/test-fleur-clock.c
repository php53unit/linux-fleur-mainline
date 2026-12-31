// SPDX-License-Identifier: GPL-2.0-only
#include "fleur-clock.c"
typedef struct { GtkOffscreenWindow parent; GtkWidget *lbl_clock, *lbl_clock2, *lbl_date; } PhoshTopPanel;
typedef GtkOffscreenWindowClass PhoshTopPanelClass;
G_DEFINE_TYPE(PhoshTopPanel, phosh_top_panel, GTK_TYPE_OFFSCREEN_WINDOW)

static void phosh_top_panel_class_init(PhoshTopPanelClass *klass)
{
	GtkWidgetClass *c = GTK_WIDGET_CLASS(klass);
	g_autofree char *xml = NULL;
	gsize len;
	g_assert_true(g_file_get_contents("clock.ui", &xml, &len, NULL));
	g_autoptr(GBytes) tpl = g_bytes_new(xml, len);
	gtk_widget_class_set_template(c, tpl);
	gtk_widget_class_bind_template_child(c, PhoshTopPanel, lbl_clock);
	gtk_widget_class_bind_template_child(c, PhoshTopPanel, lbl_clock2);
	gtk_widget_class_bind_template_child(c, PhoshTopPanel, lbl_date);
}

static void phosh_top_panel_init(PhoshTopPanel *self)
{
	gtk_widget_init_template(GTK_WIDGET(self));
}

static void settle(void)
{
	for (int n = 0; n < 12; n++) {
		while (gtk_events_pending())
			gtk_main_iteration();
		g_usleep(10000);
	}
}

static void check(GtkWidget *label, int mid)
{
	GtkWidget *window = gtk_widget_get_toplevel(label);
	PangoLayout *layout = gtk_label_get_layout(GTK_LABEL(label));
	PangoRectangle gap;
	int x, y, w;

	g_assert_true(g_regex_match_simple("^[0-9]{2}\\.[0-9]{2} [0-9]{2}:[0-9]{2}$",
					 gtk_label_get_text(GTK_LABEL(label)), 0, 0));
	gtk_label_get_layout_offsets(GTK_LABEL(label), &x, &y);
	/* GtkLabel рисует в окне родителя. Смещение уже включает allocation. */
	GtkAllocation bounds;
	gtk_widget_get_allocation(label, &bounds);
	x -= bounds.x;
	y -= bounds.y;
	g_assert_true(gtk_widget_translate_coordinates(label, window, x, y, &x, &y));
	pango_layout_get_pixel_size(layout, &w, NULL);
	pango_layout_index_to_pos(layout, 5, &gap);
	g_print("width=%d text=%d..%d gap=%d..%d\n", mid*2, x, x+w,
		x+PANGO_PIXELS(gap.x), x+PANGO_PIXELS(gap.x+gap.width));
	g_assert_cmpint(x, >=, 100);
	g_assert_cmpint(x+w, <=, 2*mid-68);
	g_assert_cmpint(x+PANGO_PIXELS(gap.x), <=, mid-14);
	g_assert_cmpint(x+PANGO_PIXELS(gap.x+gap.width), >=, mid+14);
}

int main(int argc, char **argv)
{
	gtk_init(&argc, &argv);
	GtkCssProvider *css = gtk_css_provider_new();
	gtk_css_provider_load_from_data(css,
		"window {background:#1a2634;} label {font: bold 14px Sans; color:white;}"
		"#old {padding-left:34px;}", -1, NULL);
	gtk_style_context_add_provider_for_screen(gdk_screen_get_default(), GTK_STYLE_PROVIDER(css),
						   GTK_STYLE_PROVIDER_PRIORITY_USER);
	for (int width = 320; width <= 400; width += 40) {
		PhoshTopPanel *p = g_object_new(phosh_top_panel_get_type(), NULL);
		GtkWidget *win = GTK_WIDGET(p);
		gtk_window_set_default_size(GTK_WINDOW(p), width, 96);
		gtk_widget_show_all(win);
		settle();
		g_assert_cmpint(gtk_widget_get_allocated_width(win), ==, width);
		g_assert_false(gtk_widget_get_visible(p->lbl_date));
		gtk_label_set_text(GTK_LABEL(p->lbl_clock), "Dec 26 01:29");
		gtk_label_set_text(GTK_LABEL(p->lbl_clock2), "01:29");
		settle();
		check(p->lbl_clock, width/2);
		check(p->lbl_clock2, width/2);
		/* Модуль загружен GTK из .so. Подменяем источник времени
		 * только в тестовой паре меток, сохраняя их атрибуты. */
		GtkWidget *clocks[] = {p->lbl_clock, p->lbl_clock2};
		for (int i = 0; i < 2; i++) {
			gulong id = g_signal_handler_find(clocks[i], G_SIGNAL_MATCH_ID |
				G_SIGNAL_MATCH_DETAIL, g_signal_lookup("notify", G_TYPE_OBJECT),
				g_quark_from_string("label"), NULL, NULL, NULL);
			g_assert_nonnull((gpointer)id);
			g_signal_handler_disconnect(clocks[i], id);
		}
		for (int i = 0; i < 2; i++) {
			g_autoptr(GDateTime) date = g_date_time_new_utc(2026,12,31,23,59,0);
			g_autoptr(GDateTime) next = g_date_time_add_minutes(date, i);
			clock_text(GTK_LABEL(p->lbl_clock), next);
			clock_text(GTK_LABEL(p->lbl_clock2), next);
			settle();
			g_assert_cmpstr(gtk_label_get_text(GTK_LABEL(p->lbl_clock)), ==,
					i ? "01.01 00:00" : "31.12 23:59");
			check(p->lbl_clock, width/2);
			check(p->lbl_clock2, width/2);
		}
		g_autofree char *filename = g_strdup_printf("clock-%d.png",width);
		g_autoptr(GdkPixbuf) pic = gtk_offscreen_window_get_pixbuf(GTK_OFFSCREEN_WINDOW(win));
		g_assert_true(gdk_pixbuf_save(pic, filename, "png", NULL, NULL));
		gtk_widget_destroy(win);
	}
	g_object_unref(css);
}

