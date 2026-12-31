#!/usr/bin/env python3
"""Проверка поиска SIM EINT на моделируемом DT."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[3]
source = (root / "drivers/net/wwan/fleur_ccci/port_rpc.c").read_text()
table = source[source.index("static struct eint_node_name md_eint_node[]"):
               source.index("struct eint_node_struct eint_node_prop")]
aliases = source[source.index("static const char * const md_eint_dt_names[]"):
                 source.index("static int get_eint_attr_val")]
lookup = source[source.index("void get_dtsi_eint_node("):
                source.index("int get_eint_attr_DTSVal(")]

harness = r"""
#include <assert.h>
#include <stddef.h>
#include <string.h>
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define MD_SIM_MAX 16
#define CCCI_INIT_LOG(...) do {} while (0)
struct eint_node_name { const char *node_name; int md_id, sim_id; };
struct eint_node_struct { unsigned int ExistFlag; struct eint_node_name *name; };
struct device_node { const char *name; int available; };
static struct device_node nodes[2];
static int releases, reads;
static struct device_node *of_find_node_by_name(void *from, const char *name)
{
	int i;
	for (i = 0; i < 2; i++)
		if (nodes[i].name && !strcmp(nodes[i].name, name))
			return &nodes[i];
	return NULL;
}
static int of_device_is_available(struct device_node *node)
{
	return node->available;
}
static void of_node_put(struct device_node *node)
{
	if (node)
		releases++;
}
static void get_eint_attr_val(int md_id, struct device_node *node, int index)
{
	assert(node->available);
	reads |= 1 << index;
}
"""
middle = """
static struct eint_node_struct eint_node_prop = { 0, md_eint_node };
"""
main = r"""
int main(int argc, char **argv)
{
	if (argv[1][0] == 'l') {
		nodes[0] = (struct device_node){ "md1_sim1_hot_plug_eint", 1 };
		nodes[1] = (struct device_node){ "md1_sim2_hot_plug_eint", 0 };
	} else {
		nodes[0] = (struct device_node){ "MD1_SIM1_HOT_PLUG_EINT", 1 };
	}
	get_dtsi_eint_node(0);
	assert(eint_node_prop.ExistFlag == 1);
	assert(reads == 1);
	assert(releases == (argv[1][0] == 'l' ? 2 : 1));
	return 0;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    c = Path(tmp) / "test.c"
    binary = Path(tmp) / "test"
    c.write_text(harness + table + middle + aliases + lookup + main)
    subprocess.run(["cc", "-Wall", "-Werror", "-Wno-unused-parameter",
                    str(c), "-o", str(binary)], check=True)
    for mode in ("lowercase", "legacy"):
        subprocess.run([str(binary), mode], check=True)
print("Поиск SIM EINT проверен")
