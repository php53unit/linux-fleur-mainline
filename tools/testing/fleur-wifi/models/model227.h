#include <linux/firmware.h>
#include <linux/platform_device.h>

struct request227 {
	const char *name;
	int result;
	bool released;
	bool layout;
};

static int load227(struct device *dev, struct request227 *req)
{
	static const char expected[] = "FLEUR227";
	const struct firmware *fw;

	req->result = request_firmware_direct(&fw, req->name, dev);
	if (req->result)
		return req->result;
	/* Это контрольная строка стенда. Данные не передаются устройству. */
	if (req->layout)
		req->result = layout228(fw->data, fw->size);
	else if (fw->size != sizeof(expected) - 1)
		req->result = -EMSGSIZE;
	else if (memcmp(fw->data, expected, fw->size))
		req->result = -EBADMSG;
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
	unsigned int i;

	for (i = 0; i < ARRAY_SIZE(files); i++) {
		struct request227 input = {
			.name = files[i], .result = -EINPROGRESS, .layout = i >= 4
		};
		struct request227 snapshot;
		struct platform_device *pdev;
		unsigned int f = *freed, r = *removed;
		bool bound;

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
		printk(KERN_INFO "V%u_FW %u %d %u %u %u %u\n",
		       input.layout ? 229U : 227U, i, snapshot.result,
		       snapshot.released, bound, *removed - r, *freed - f);
	}
	return 0;
}
