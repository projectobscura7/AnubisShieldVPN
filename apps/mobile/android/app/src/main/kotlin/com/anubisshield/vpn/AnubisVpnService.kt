package com.anubisshield.vpn

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.SharedPreferences
import android.net.VpnService
import android.os.Build
import android.os.ParcelFileDescriptor
import android.util.Log

class AnubisVpnService : VpnService() {
	companion object {
		const val ACTION_CONNECT = "com.anubisshield.vpn.action.CONNECT"
		const val ACTION_DISCONNECT = "com.anubisshield.vpn.action.DISCONNECT"
		const val EXTRA_ENDPOINT = "endpoint"
		const val EXTRA_CLIENT_ADDRESS = "client_address"
		const val EXTRA_DNS = "dns"

		private const val CHANNEL_ID = "anubis_vpn_channel"
		private const val NOTIFICATION_ID = 4401
		private const val TAG = "AnubisVpnService"
		private const val PREFS_NAME = "anubis_vpn_state"
		private const val PREF_ACTIVE = "active"
		private const val PREF_MODE = "mode"
		private const val PREF_ENDPOINT = "endpoint"

		@Volatile
		private var isTunnelEstablished: Boolean = false

		@Volatile
		private var currentTunnelMode: String = "native-vpn-interface-experimental"

		@Volatile
		private var currentEndpoint: String = "n/a"

		fun tunnelState(context: Context): Map<String, Any> {
			val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
			return mapOf(
				"mode" to prefs.getString(PREF_MODE, currentTunnelMode).orEmpty().ifBlank { currentTunnelMode },
				"active" to prefs.getBoolean(PREF_ACTIVE, isTunnelEstablished),
				"endpoint" to prefs.getString(PREF_ENDPOINT, currentEndpoint).orEmpty().ifBlank { currentEndpoint },
			)
		}
	}

	private var vpnInterface: ParcelFileDescriptor? = null

	override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
		when (intent?.action) {
			ACTION_DISCONNECT -> {
				Log.i(TAG, "event=disconnect_request")
				teardownTunnel()
				stopForeground(true)
				stopSelf()
				Log.i(TAG, "event=disconnect_complete")
				return START_NOT_STICKY
			}
			ACTION_CONNECT -> {
				val endpoint = intent.getStringExtra(EXTRA_ENDPOINT)
				val clientAddress = intent.getStringExtra(EXTRA_CLIENT_ADDRESS)
				val dns = intent.getStringArrayListExtra(EXTRA_DNS).orEmpty()
				Log.i(
					TAG,
					"event=connect_request endpoint=${endpoint ?: "n/a"} client_address=${clientAddress ?: "n/a"} dns=${dns.joinToString(",")}",
				)
				establishTunnel(clientAddress, dns, endpoint)
				startForeground(NOTIFICATION_ID, buildNotification(endpoint))
				Log.i(TAG, "event=connect_complete active=$isTunnelEstablished mode=$currentTunnelMode")
				return START_STICKY
			}
			else -> {
				startForeground(NOTIFICATION_ID, buildNotification(null))
				return START_STICKY
			}
		}
	}

	private fun establishTunnel(clientAddress: String?, dnsServers: List<String>, endpoint: String?) {
		teardownTunnel()

		try {
			val (address, prefixLength) = parseAddress(clientAddress)
			val builder = Builder()
				.setSession("AnubisShield VPN")
				.setMtu(1280)
				.addAddress(address, prefixLength)

			// Keep route scope narrow in experimental mode to avoid hijacking all traffic.
			builder.addRoute(address, prefixLength)

			if (dnsServers.isNotEmpty()) {
				dnsServers.forEach { dns ->
					builder.addDnsServer(dns)
				}
			} else {
				builder.addDnsServer("1.1.1.1")
			}

			val established = builder.establish()
			if (established == null) {
				isTunnelEstablished = false
				currentEndpoint = endpoint ?: "n/a"
				persistTunnelState(false, currentTunnelMode, currentEndpoint)
				Log.e(TAG, "event=tunnel_establish_failed reason=builder_returned_null")
				return
			}

			vpnInterface = established
			isTunnelEstablished = true
			currentEndpoint = endpoint ?: "n/a"
			persistTunnelState(true, currentTunnelMode, currentEndpoint)
			Log.i(TAG, "event=tunnel_established endpoint=$currentEndpoint")
		} catch (error: Exception) {
			isTunnelEstablished = false
			currentEndpoint = endpoint ?: "n/a"
			persistTunnelState(false, currentTunnelMode, currentEndpoint)
			Log.e(TAG, "event=tunnel_establish_failed reason=${error.javaClass.simpleName} message=${error.message}")
		}
	}

	private fun teardownTunnel() {
		try {
			vpnInterface?.close()
		} catch (_: Exception) {
			// Ignore close failures in teardown path.
		} finally {
			vpnInterface = null
			isTunnelEstablished = false
			currentEndpoint = "n/a"
			persistTunnelState(false, currentTunnelMode, currentEndpoint)
		}
	}

	private fun persistTunnelState(active: Boolean, mode: String, endpoint: String) {
		getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
			.edit()
			.putBoolean(PREF_ACTIVE, active)
			.putString(PREF_MODE, mode)
			.putString(PREF_ENDPOINT, endpoint)
			.apply()
	}

	private fun parseAddress(clientAddress: String?): Pair<String, Int> {
		if (clientAddress.isNullOrBlank()) {
			return Pair("10.12.0.5", 32)
		}

		val split = clientAddress.split("/")
		if (split.size != 2) {
			return Pair("10.12.0.5", 32)
		}

		val prefix = split[1].toIntOrNull() ?: 32
		return Pair(split[0], prefix)
	}

	private fun buildNotification(endpoint: String?): Notification {
		ensureNotificationChannel()

		val contentIntent = PendingIntent.getActivity(
			this,
			0,
			Intent(this, MainActivity::class.java),
			if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
				PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
			} else {
				PendingIntent.FLAG_UPDATE_CURRENT
			},
		)

		val contentText = if (endpoint.isNullOrBlank()) {
			"Connected (development mode)"
		} else {
			"Endpoint: $endpoint"
		}

		val builder: Notification.Builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
			Notification.Builder(this, CHANNEL_ID)
		} else {
			Notification.Builder(this)
		}

		return builder
			.setSmallIcon(android.R.drawable.ic_lock_lock)
			.setContentTitle("AnubisShield VPN")
			.setContentText(contentText)
			.setOngoing(true)
			.setContentIntent(contentIntent)
			.build()
	}

	private fun ensureNotificationChannel() {
		if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) {
			return
		}

		val manager = getSystemService(NotificationManager::class.java)
		if (manager.getNotificationChannel(CHANNEL_ID) != null) {
			return
		}

		val channel = NotificationChannel(
			CHANNEL_ID,
			"Anubis VPN",
			NotificationManager.IMPORTANCE_LOW,
		)
		manager.createNotificationChannel(channel)
	}

	override fun onDestroy() {
		teardownTunnel()
		super.onDestroy()
	}
}
