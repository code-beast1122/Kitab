# How the Internet Works

The Internet is a global network of interconnected computers that communicate using standardized protocols. Rather than relying on a single central hub, it is designed as a decentralized web of networks operated by universities, businesses, governments, and Internet Service Providers (ISPs).

## Packets and Routing

When you send an email or load a web page, the data is not sent as one giant stream. Instead, it is broken into small pieces called **packets**. Each packet carries a small chunk of the message along with a header containing the sender's address, the destination address, and a sequence number.

Specialized devices called **routers** examine the destination address on each packet and forward it along the best available path toward its target. Because packets can take different routes, they may arrive out of order; the receiving computer uses the sequence numbers to reassemble them into the original message.

## IP Addresses and DNS

Every device connected to the Internet is assigned a numerical **IP (Internet Protocol) address**, such as `192.0.2.1` (IPv4) or `2001:db8::1` (IPv6). Because humans remember names more easily than strings of numbers, the **Domain Name System (DNS)** acts like a phonebook for the Internet, translating human-readable domain names like `example.org` into their corresponding IP addresses.

## TCP and UDP

Two core transport protocols sit on top of IP:

- **TCP (Transmission Control Protocol)** guarantees reliable delivery. If a packet goes missing or arrives corrupted, TCP detects the gap and requests a retransmission. This makes TCP ideal for web pages, file downloads, and email.
- **UDP (User Datagram Protocol)** skips acknowledgments and retransmissions to minimize delay. Video calls, online games, and live streams often prefer UDP because a slightly stale frame is less useful than keeping up in real time.

## HTTP, HTTPS, and TLS

When your browser fetches a web page, it speaks **HTTP (Hypertext Transfer Protocol)**—or **HTTPS**, which wraps HTTP inside **TLS (Transport Layer Security)** encryption. TLS ensures three things:

1. **Confidentiality**: eavesdroppers on the network cannot read the data in transit.
2. **Integrity**: the data cannot be silently altered on the way.
3. **Authentication**: digital certificates verify that you are talking to the real server, not an impostor.

## Undersea Cables and Wireless Last Miles

Although Wi-Fi and cellular towers connect our phones and laptops to local networks, over 95% of intercontinental Internet traffic travels through fiber-optic cables laid across the ocean floor. Pulses of laser light carry terabits of data per second through hair-thin glass strands, linking continents in milliseconds.
