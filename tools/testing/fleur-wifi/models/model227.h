#include <linux/firmware.h>
#include <linux/platform_device.h>

struct sample236 {
	u32 target, word;
	unsigned int pre, post;
	const char *fixture;
	unsigned int version;
};

struct request227 {
	const struct sample236 *sample;
	bool requested;
	size_t size;
	const char *name;
	int result;
	bool released;
	bool layout;
};

static int load227(struct device *dev, struct request227 *req)
{
	static const char expected[] = "FLEUR227";
	const struct firmware *fw;

	if (req->sample) {
		const struct sample236 *s = req->sample;

		/* Не используем совпавший ID при исчерпании любого опроса. */
		if (s->pre >= 10 || s->post >= 10)
			return req->result = -ETIMEDOUT;
		if ((s->target != 0x6631 && s->target != 0x6635) ||
		    (s->word >> 16) != s->target)
			return req->result = -ENODEV;
		/* Подмена входа только в отрицательных опытах стенда. */
		req->name = s->fixture ? s->fixture :
			    s->target == 0x6635 ? "fleur-lab229/2a" : "fleur-lab229/2";
	}
	req->requested = true;
	req->result = request_firmware_direct(&fw, req->name, dev);
	if (req->result)
		return req->result;
	req->size = fw->size;
	if (req->layout)
		req->result = layout228(fw->data, fw->size);
	else if (fw->size != sizeof(expected) - 1)
		req->result = -EMSGSIZE;
	else if (memcmp(fw->data, expected, fw->size))
		req->result = -EBADMSG;
	if (!req->result && req->layout && req->sample)
		req->result = profile238(fw->data, fw->size, req->sample->target);
	release_firmware(fw);
	req->released = true;
	return req->result;
}

static int run227(const char *name, const struct resource *irq,
		  unsigned int *freed, unsigned int *removed)
{
	static const char * const files[] = {
		"fleur-lab227/missing", "fleur-lab227/short",
		"fleur-lab227/wrong", "fleur-lab227/ok",
		"fleur-lab229/2", "fleur-lab229/bad", "fleur-lab229/2a"
	};
	static const struct sample236 samples[] = {
		{ 0x6631, 0x66310000, 0, 0 },
		{ 0x6635, 0x66350000, 10, 0 },
		{ 0x6635, 0x66350000, 0, 10 },
		{ 0x6635, 0x66316635, 0, 0 },
		{ 0xffff, 0xffff0000, 0, 0 },
		{ 0x6635, 0x66350000, 9, 9 },
		{ 0x6631, 0x66310000, 0, 0, "fleur-lab229/2a", 238 },
		{ 0x6635, 0x66350000, 0, 0, "fleur-lab229/2", 238 },
		{ 0x6631, 0x66310000, 0, 0, "fleur-lab229/shift", 238 },
		{ 0x6631, 0x66310000, 0, 0, "fleur-lab229/addr", 239 },
		{ 0x6631, 0x66310000, 0, 0, "fleur-lab229/flags", 239 },
	};
	unsigned int i;

	for (i = 0; i < ARRAY_SIZE(files) + ARRAY_SIZE(samples); i++) {
		struct request227 input = {
			.result = -EINPROGRESS, .layout = i >= 4
		};
		struct request227 snapshot;
		struct platform_device *pdev;
		unsigned int f = *freed, r = *removed;
		bool bound;

		if (i < ARRAY_SIZE(files))
			input.name = files[i];
		else
			input.sample = &samples[i - ARRAY_SIZE(files)];
		pdev = platform_device_register_resndata(NULL, name, PLATFORM_DEVID_NONE,
						       irq, 1, &input, sizeof(input));
		if (IS_ERR(pdev))
			return PTR_ERR(pdev);
		/* Копия platform_data принадлежит устройству до удаления. */
		device_lock(&pdev->dev);
		snapshot = *(struct request227 *)dev_get_platdata(&pdev->dev);
		bound = device_is_bound(&pdev->dev);
		device_unlock(&pdev->dev);
		platform_device_unregister(pdev);
		if (input.sample) {
			printk(KERN_INFO "V%u_GATE %zu %d %u %zu %u %u %u %u\n",
			       input.sample->version ?: 236U,
			       i - ARRAY_SIZE(files), snapshot.result, snapshot.requested,
			       snapshot.size, snapshot.released, bound, *removed - r, *freed - f);
			continue;
		}
		printk(KERN_INFO "V%u_FW %u %d %u %u %u %u\n",
		       input.layout ? 229U : 227U, i, snapshot.result,
		       snapshot.released, bound, *removed - r, *freed - f);
	}
	return 0;
}
