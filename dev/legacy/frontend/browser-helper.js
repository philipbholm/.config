(() => {
	const frame = () => document.getElementById('app');
	const T = {
		log: [],
		errors: [],
		w: () => frame().contentWindow,
		d: () => frame().contentDocument,
		sleep: ms => new Promise(resolve => setTimeout(resolve, ms)),
		text: (limit = 3000) => frame().contentDocument.body.innerText.slice(0, limit),
		hook() {
			const w = T.w();
			if (w.__hooked) return 'already hooked';
			w.__hooked = true;
			const prototype = w.XMLHttpRequest.prototype;
			const open = prototype.open;
			const send = prototype.send;
			prototype.open = function (method, url) {
				this.__url = url;
				this.__method = method;
				return open.apply(this, arguments);
			};
			prototype.send = function (body) {
				const entry = {
					u: this.__url,
					m: this.__method,
					b: typeof body === 'string' ? body.slice(0, 6000) : String(body)
				};
				T.log.push(entry);
				this.addEventListener('load', () => {
					entry.s = this.status;
					try {
						entry.r = String(this.responseText).slice(0, 3000);
					} catch (error) {
						entry.r = '';
					}
				});
				return send.apply(this, arguments);
			};
			w.addEventListener('error', event =>
				T.errors.push(String((event.error && event.error.stack) || event.message).slice(0, 800))
			);
			return 'hooked';
		},
		async open(path, wait = 6000) {
			await new Promise(resolve => {
				frame().addEventListener('load', resolve, { once: true });
				frame().src = location.origin + path;
			});
			T.hook();
			await T.sleep(wait);
			return T.w().location.pathname;
		},
		net(count = 10, skip = /trackTransactionProgress|getProject"|getUser/) {
			return JSON.stringify(
				T.log
					.filter(entry => !skip.test(entry.b))
					.slice(-count)
					.map(entry => [
						entry.u.replace('http://localhost:', '').split('?')[0],
						(entry.b.match(/"method":"(\w+)"/) || [])[1] || entry.m,
						entry.s,
						(entry.r || '').slice(0, 200)
					])
			);
		},
		async click(text, selector = 'button, a, [role=button], p, span, div, label, li', wait = 1500) {
			const matches = [...T.d().querySelectorAll(selector)].filter(
				node => node.innerText && node.innerText.trim() === text && node.offsetParent !== null
			);
			if (!matches.length) return 'NOT FOUND: ' + text;
			const node = matches[matches.length - 1];
			node.scrollIntoView({ block: 'center' });
			for (const type of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) {
				node.dispatchEvent(new (T.w().MouseEvent)(type, { bubbles: true, cancelable: true, view: T.w() }));
			}
			await T.sleep(wait);
			return 'clicked ' + text;
		},
		async upload(name, content, type = 'text/csv') {
			const w = T.w();
			const input = T.d().querySelector('input[type=file]');
			if (!input) return 'no file input';
			const transfer = new w.DataTransfer();
			transfer.items.add(new w.File([content], name, { type }));
			input.files = transfer.files;
			input.dispatchEvent(new w.Event('change', { bubbles: true }));
			await T.sleep(2500);
			return 'uploaded';
		},
		controls: () => [...T.d().querySelectorAll('.select__control')].filter(node => node.offsetParent !== null),
		selects: () => JSON.stringify(T.controls().map(node => node.innerText)),
		async openSelect(index) {
			const control = T.controls()[index];
			control.scrollIntoView({ block: 'center' });
			control.dispatchEvent(
				new (T.w().MouseEvent)('mousedown', { bubbles: true, cancelable: true, view: T.w(), button: 0 })
			);
			await T.sleep(500);
			return [...T.d().querySelectorAll('.select__option')].map(option => option.innerText);
		},
		async closeSelect() {
			if (T.d().activeElement) T.d().activeElement.blur();
			await T.sleep(300);
		},
		async pick(index, text) {
			const options = await T.openSelect(index);
			const option = [...T.d().querySelectorAll('.select__option')].find(
				node => node.innerText.trim() === text
			);
			if (!option) {
				await T.closeSelect();
				return 'NO OPTION ' + text + ' in ' + JSON.stringify(options);
			}
			option.dispatchEvent(new (T.w().MouseEvent)('mousedown', { bubbles: true, cancelable: true, view: T.w() }));
			option.click();
			await T.sleep(700);
			return 'picked ' + text;
		}
	};
	window.T = T;
	return T.hook();
})();
