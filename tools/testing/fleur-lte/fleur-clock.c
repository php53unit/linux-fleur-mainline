// SPDX-License-Identifier: GPL-2.0-only
/* Только Phosh 0.46 с проверенным top-panel.ui. Штатная привязка часов
 * продолжает будить обе метки при смене минуты и часового пояса. */
#include <gtk/gtk.h>
#include <gmodule.h>

#define GAP 36

static void clock_text(GtkLabel *label, GDateTime *now)
{
	g_autofree char *text = g_date_time_format(now, "%d.%m %H:%M");

	if (g_strcmp0(gtk_label_get_text(label), text))
		gtk_label_set_text(label, text);
}

static void update(GtkLabel *label, GParamSpec *spec, gpointer data)
{
	g_autoptr(GDateTime) now = g_date_time_new_now_local();

	clock_text(label, now);
}

/* Измеряем границы пробела в координатах поверхности, без текста часов. */
static void allocated(GtkWidget *label, GtkAllocation *size, gpointer mode)
{
	GtkWidget *window = gtk_widget_get_toplevel(label);
	PangoLayout *layout = gtk_label_get_layout(GTK_LABEL(label));
	PangoRectangle space;
	int x, y, start, end, mid = gtk_widget_get_allocated_width(window) / 2;

	if (!gtk_widget_get_mapped(label) || size->width < GAP || mid < 160)
		return;
	gtk_label_get_layout_offsets(GTK_LABEL(label), &x, &y);
	/* GtkLabel рисует в окне родителя. Смещение уже включает allocation. */
	GtkAllocation bounds;
	gtk_widget_get_allocation(label, &bounds);
	x -= bounds.x;
	y -= bounds.y;
	if (!gtk_widget_translate_coordinates(label, window, x, y, &x, &y))
		return;
	pango_layout_index_to_pos(layout, 5, &space);
	start = x + PANGO_PIXELS(space.x);
	end = start + PANGO_PIXELS(space.width);
	if (end - start != GAP)
		return;
	g_message("Fleur clock %s mid=%d gap=%d..%d", (char *)mode, mid, start, end);
	g_signal_handlers_disconnect_by_func(label, allocated, mode);
}

static void setup(GtkWidget *label, const char *mode)
{
	GtkCssProvider *css = gtk_css_provider_new();
	PangoAttrList *attrs = pango_attr_list_new();
	PangoRectangle ink = {0}, logical = { .width = GAP * PANGO_SCALE };
	PangoAttribute *gap = pango_attr_shape_new(&ink, &logical);

	/* Пробел строго по ширине выреза с запасом независимо от шрифта.
	 * На телефоне уже есть пользовательский отступ старых двух строк. */
	gap->start_index = 5;
	gap->end_index = 6;
	pango_attr_list_insert(attrs, gap);
	pango_attr_list_insert(attrs, pango_attr_font_features_new("tnum=1"));
	gtk_label_set_attributes(GTK_LABEL(label), attrs);
	pango_attr_list_unref(attrs);
	gtk_css_provider_load_from_data(css,
		"label { padding-left: 0; padding-right: 0; margin-left: 0; margin-right: 0; }",
		-1, NULL);
	gtk_style_context_add_provider(gtk_widget_get_style_context(label),
		GTK_STYLE_PROVIDER(css), GTK_STYLE_PROVIDER_PRIORITY_USER + 1);
	g_object_unref(css);
	gtk_widget_set_direction(label, GTK_TEXT_DIR_LTR);
	gtk_label_set_xalign(GTK_LABEL(label), 0.5);
	g_signal_connect(label, "notify::label", G_CALLBACK(update), NULL);
	g_signal_connect_after(label, "size-allocate", G_CALLBACK(allocated), (gpointer)mode);
	update(GTK_LABEL(label), NULL, NULL);
}

static gboolean panel_map(GSignalInvocationHint *hint, guint n,
			  const GValue *args, gpointer data)
{
	GtkWidget *panel = g_value_get_object(args);
	GtkWidget *bar, *shade, *date;
	GType type = G_OBJECT_TYPE(panel);

	if (g_strcmp0(g_type_name(type), "PhoshTopPanel") ||
	    g_object_get_data(G_OBJECT(panel), "fleur-clock"))
		return TRUE;
	bar = GTK_WIDGET(gtk_widget_get_template_child(panel, type, "lbl_clock"));
	shade = GTK_WIDGET(gtk_widget_get_template_child(panel, type, "lbl_clock2"));
	date = GTK_WIDGET(gtk_widget_get_template_child(panel, type, "lbl_date"));
	if (!GTK_IS_LABEL(bar) || !GTK_IS_LABEL(shade) || !GTK_IS_LABEL(date))
		return TRUE;
	g_object_set_data(G_OBJECT(panel), "fleur-clock", GINT_TO_POINTER(1));
	setup(bar, "panel");
	setup(shade, "shade");
	gtk_widget_set_no_show_all(date, TRUE);
	gtk_widget_hide(date);
	gtk_widget_set_valign(gtk_widget_get_parent(shade), GTK_ALIGN_CENTER);
	return TRUE;
}

G_MODULE_EXPORT void gtk_module_init(gint *argc, gchar ***argv)
{
	/* Не передавать путь к модулю приложениям, запускаемым из оболочки. */
	const char *previous = g_getenv("FLEUR_PREVIOUS_GTK_MODULES");
	if (previous && *previous)
		g_setenv("GTK_MODULES", previous, TRUE);
	else
		g_unsetenv("GTK_MODULES");
	g_unsetenv("FLEUR_PREVIOUS_GTK_MODULES");
	g_type_class_ref(GTK_TYPE_WIDGET);
	g_signal_add_emission_hook(g_signal_lookup("map", GTK_TYPE_WIDGET),
				   0, panel_map, NULL, NULL);
}

