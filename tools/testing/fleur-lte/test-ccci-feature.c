// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include "fleur-ccci-feature.h"

int main(void)
{
	assert(fleur_ccci_feature_matches(1, 2, 2, 0));
	assert(!fleur_ccci_feature_matches(1, 2, 3, 0));
	assert(!fleur_ccci_feature_matches(0, 0, 0, 0));
	assert(fleur_ccci_feature_matches(1, 2, 3, 1));
	assert(fleur_ccci_feature_matches(1, 2, 2, 1));
	assert(!fleur_ccci_feature_matches(1, 3, 2, 1));
	assert(!fleur_ccci_feature_matches(0, 0, 3, 1));
	return 0;
}
