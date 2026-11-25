const flags = {
	teamCoreCoreUpsertImport: true,
	teamCoreCodelistCodelistEnabled: true
};
const client = {
	getContext: () => ({ kind: 'multi', user: { key: 'offline' } }),
	identify: () => Promise.resolve(flags),
	variation: (key, fallback) => (key in flags ? flags[key] : fallback),
	allFlags: () => flags,
	on: () => {},
	off: () => {},
	track: () => {},
	flush: () => Promise.resolve(),
	waitForInitialization: () => Promise.resolve(),
	waitUntilReady: () => Promise.resolve()
};
module.exports = {
	withLDProvider: () => Component => Component,
	useFlags: () => flags,
	useLDClient: () => client,
	basicLogger: () => ({})
};
