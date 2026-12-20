/* SPDX-License-Identifier: GPL-2.0 */
	/* Gen4m публикует wiphy раньше probe AXI. До этого проверяем
	 * происхождение обоих пулов и результат защиты WMT. */
	{
		struct miel_wmt_regions pools;

		ret = miel_stage_pools(&pools);
		if (ret)
			return ret;
		if (pools.conn != gConEmiPhyBaseFinal || pools.conn_size != gConEmiSizeFinal)
			return -ESTALE;
		ret = miel_check_ram_fw();
		if (ret) {
			pr_err("MIEL19 Gen4m firmware_error=%d\n", ret);
			return ret;
		}
		ret = miel_wmt_require_emi();
		if (ret) {
			pr_info("MIEL19 Gen4m WMT_EMI27=%d before_wiphy=1\n", ret);
			return ret;
		}
		ret = kalSetDrvEmiMpuProtection(pools.wifi, 0, pools.wifi_size);
		if (ret)
			return ret;
	}
