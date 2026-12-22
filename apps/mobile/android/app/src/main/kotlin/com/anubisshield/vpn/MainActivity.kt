package com.anubisshield.vpn

import android.app.Activity
import android.content.Intent
import android.net.VpnService
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.embedding.android.FlutterActivity
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
	private var pendingConnectResult: MethodChannel.Result? = null
	private var pendingConnectArgs: Map<String, Any?>? = null

	companion object {
		private const val CHANNEL_NAME = "anubis/vpn"
		private const val VPN_PREPARE_REQUEST_CODE = 7011
	}

	override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
		super.configureFlutterEngine(flutterEngine)

		MethodChannel(
			flutterEngine.dartExecutor.binaryMessenger,
			CHANNEL_NAME,
		).setMethodCallHandler { call, result ->
			when (call.method) {
				"connect" -> handleConnect(call.arguments as? Map<String, Any?>, result)
				"disconnect" -> {
					stopVpnService()
					result.success(null)
				}
				"getTunnelState" -> result.success(AnubisVpnService.tunnelState(this))
				else -> result.notImplemented()
			}
		}
	}

	@Suppress("DEPRECATION")
	private fun handleConnect(args: Map<String, Any?>?, result: MethodChannel.Result) {
		if (pendingConnectResult != null) {
			result.error("connect_in_progress", "A VPN connection request is already in progress.", null)
			return
		}

		val prepareIntent = VpnService.prepare(this)
		if (prepareIntent == null) {
			startVpnService(args)
			result.success(null)
			return
		}

		pendingConnectResult = result
		pendingConnectArgs = args
		startActivityForResult(prepareIntent, VPN_PREPARE_REQUEST_CODE)
	}

	@Suppress("DEPRECATION")
	override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
		super.onActivityResult(requestCode, resultCode, data)

		if (requestCode != VPN_PREPARE_REQUEST_CODE) {
			return
		}

		val result = pendingConnectResult
		val args = pendingConnectArgs
		pendingConnectResult = null
		pendingConnectArgs = null

		if (result == null) {
			return
		}

		if (resultCode != Activity.RESULT_OK) {
			result.error("permission_denied", "VPN permission was denied by user.", null)
			return
		}

		if (VpnService.prepare(this) != null) {
			result.error("permission_unavailable", "VPN permission was not granted.", null)
			return
		}

		startVpnService(args)
		result.success(null)
	}

	private fun startVpnService(args: Map<String, Any?>?) {
		val endpoint = args?.get("endpoint") as? String
		val clientAddress = args?.get("client_address") as? String
		val dns = when (val raw = args?.get("dns")) {
			is List<*> -> ArrayList(raw.mapNotNull { it as? String })
			else -> arrayListOf<String>()
		}
		val intent = Intent(this, AnubisVpnService::class.java).apply {
			action = AnubisVpnService.ACTION_CONNECT
			if (endpoint != null) {
				putExtra(AnubisVpnService.EXTRA_ENDPOINT, endpoint)
			}
			if (clientAddress != null) {
				putExtra(AnubisVpnService.EXTRA_CLIENT_ADDRESS, clientAddress)
			}
			putStringArrayListExtra(AnubisVpnService.EXTRA_DNS, dns)
		}
		startService(intent)
	}

	private fun stopVpnService() {
		val intent = Intent(this, AnubisVpnService::class.java).apply {
			action = AnubisVpnService.ACTION_DISCONNECT
		}
		startService(intent)
	}
}
