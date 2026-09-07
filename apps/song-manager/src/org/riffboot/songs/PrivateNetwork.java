package org.riffboot.songs;

import java.net.Inet4Address;
import java.net.InetAddress;

/** Network policy kept Android-free so it can be host tested. */
public final class PrivateNetwork {
    private PrivateNetwork() {}

    public static boolean isPrivateIpv4(InetAddress address) {
        if (!(address instanceof Inet4Address)) {
            return false;
        }
        byte[] bytes = address.getAddress();
        int first = bytes[0] & 0xff;
        int second = bytes[1] & 0xff;
        return first == 10
                || (first == 172 && second >= 16 && second <= 31)
                || (first == 192 && second == 168);
    }

    public static String authority(InetAddress address, int port) {
        if (!isPrivateIpv4(address) || port < 1 || port > 65535) {
            throw new IllegalArgumentException("A private IPv4 address and valid port are required");
        }
        return address.getHostAddress() + ":" + port;
    }

    public static boolean hostAllowed(String host, String authority) {
        return host != null && host.equalsIgnoreCase(authority);
    }

    public static boolean originAllowed(String origin, String authority) {
        return origin == null || origin.equalsIgnoreCase("http://" + authority);
    }
}
