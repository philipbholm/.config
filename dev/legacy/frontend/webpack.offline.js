const path = require('path');

const base = require(path.join(process.cwd(), 'webpack.config.js'));

module.exports = (env, arg) => {
	const config = base(env, arg);
	config.resolve.alias = {
		...config.resolve.alias,
		'launchdarkly-react-client-sdk$': path.join(__dirname, 'launchdarkly-stub.js')
	};
	config.devServer = {
		...config.devServer,
		setupMiddlewares: (middlewares, devServer) => {
			devServer.app.get('/offline-shell', (_request, response) => {
				response.sendFile(path.join(__dirname, 'shell.html'));
			});
			return middlewares;
		}
	};
	return config;
};
