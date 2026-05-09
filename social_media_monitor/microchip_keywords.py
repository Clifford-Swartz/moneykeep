"""
Microchip Technology related keywords for filtering posts.
"""

# Comprehensive Microchip Technology keywords
MICROCHIP_KEYWORDS = {
    # Company names
    'microchip', 'mchp', 'atmel', 'microsemi', 
    
    # Microcontroller families
    'pic', 'pic10', 'pic12', 'pic16', 'pic18', 'pic24', 'pic32', 'dspic', 'dspic30', 'dspic33',
    'avr', 'atmega', 'attiny', 'atxmega', 'atmega328', 'atmega2560', 'atmega32u4',
    'sam', 'samd', 'samd21', 'samd51', 'same', 'samv', 'sams', 'saml', 'samg', 'sam3', 'sam4',
    'atsam', 'atsamd', 'atsame',
    
    # 32-bit MCUs
    'pic32mx', 'pic32mz', 'pic32mk', 'pic32mm', 'pic32mz', 'pic32cm', 'pic32ck',
    
    # Development tools
    'mplab', 'mplabx', 'mplab x', 'xc8', 'xc16', 'xc32', 'xc-dsc',
    'pickit', 'pickit3', 'pickit4', 'pickit5',
    'icd', 'icd3', 'icd4', 'icd5', 'real ice', 'realice',
    'snap', 'mplab snap',
    'atmel studio', 'microchip studio', 'avr studio',
    'harmony', 'mplab harmony', 'mcc', 'mplab code configurator',
    
    # Programmers and debuggers
    'avrisp', 'avr isp', 'avrispii', 'avr dragon', 'atmel-ice', 'atmel ice',
    'jtagice', 'jtag ice', 'avrone',
    
    # Communication protocols/peripherals often associated with Microchip
    'miwi', 'lorawan', 'can-fd', 'lin bus',
    
    # Popular Microchip chips
    'atmega328p', 'pic16f877', 'pic16f877a', 'pic18f4550', 'pic16f84', 'pic16f628',
    
    # Microchip specific technologies
    'xlp', 'nanopower', 'picotechnology', 'pico power',
    'core independent', 'cip', 'intelligent analog',
    'qtouch', 'maxtouchʼ', 'gestic', 'growl',
    
    # Memory products
    'eeprom', '24lc', '25lc', '93lc', 'sram', '23k', 'serial eeprom',
    
    # Analog products
    'mcp', 'mcp3008', 'mcp3208', 'mcp4725', 'mcp23017', 'mcp2515',
    'mcp73', 'mcp1700', 'mcp6002', 'mcp9808',
    
    # Wireless
    'rn2483', 'rn2903', 'rn4020', 'rn4678', 'rn4870', 'rn4871',
    'ata8510', 'ata5831', 'winc1500', 'wilc1000',
    
    # Power management
    'mic5219', 'tc1262', 'mcp16301', 'mcp16311',
    
    # Ethernet controllers
    'enc28j60', 'enc424j600', 'lan8720', 'lan9252',
    
    # Touch and HMI
    'mtch', 'cap1188', 'at42qt',
    
    # Security
    'atecc608', 'atecc508', 'ataes132', 'cryptoauth',
    
    # Forums and communities
    'avrfreaks', 'avr freaks', 'piclist',
    
    # Common project terms with Microchip
    'arduino uno', 'arduino mega',  # Use AVR chips
    'chipkit',  # PIC32 based
}

# Convert all to lowercase for case-insensitive matching
MICROCHIP_KEYWORDS = {keyword.lower() for keyword in MICROCHIP_KEYWORDS}