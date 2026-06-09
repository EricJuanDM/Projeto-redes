import socket
import threading
import time

# Configurações de Endereçamento de Rede
HOST_ESCUTA = '0.0.0.0'       # Escuta em todas as placas de rede locais
MULTICAST_GRUPO = '224.1.1.1' # IP de Classe D reservado para o streaming
PORTA_MULTICAST = 5007        # Porta onde o streaming de firmware será injetado
PORTA_AVISO = 5008            # Porta Unicast onde o servidor gerencia os clientes ativos

# Dicionário dinâmico para gerenciar o estado dos dispositivos na rede
# Estrutura: { (IP, Porta_Cliente): {"tipo": "sensor/camera", "status": "Pronto"} }
clientes_ativos = {} 

# REGRA DE NEGÓCIO: Quantidade exata de clientes para liberar o sistema
MIN_CLIENTES_OBRIGATORIO = 3 

# CONFIGURAÇÃO DE INFRAESTRUTURA: Fatiamento do firmware
TOTAL_PACOTES_FIRMWARE = 5  

FIRMWARES = {
    "1": {"id": "FW_SENSOR_TEMP_V2", "tipo": "sensor"},
    "2": {"id": "FW_CAMERA_SEG_V5", "tipo": "camera"}
}

def escutar_avisos_clientes():
    """ Escuta os registros iniciais Unicast e os ACKs de conclusão dos clientes """
    sock_aviso = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock_aviso.bind((HOST_ESCUTA, PORTA_AVISO))
    
    while True:
        dados, addr = sock_aviso.recvfrom(1024)
        mensagem = dados.decode('utf-8')
        
        # EVENTO 1: Registro Inicial do Cliente via Unicast UDP
        if mensagem.startswith("ATIVO:"):
            tipo_cliente = message_parts = mensagem.split(":")[1]
            if addr not in clientes_ativos:
                # O servidor captura o IP e a Porta dinâmica que o cliente usou para enviar o Unicast
                clientes_ativos[addr] = {"tipo": tipo_cliente, "status": "Pronto"}
                print(f"\n[+] Dispositivo detectado via Unicast em {addr} | Tipo: {tipo_cliente.upper()}")
                print(f"[STATUS] Clientes prontos: {len(clientes_ativos)} / {MIN_CLIENTES_OBRIGATORIO}")
        
        # EVENTO 2: Handshake de Finalização (ACK de sucesso enviado pelo cliente)
        elif mensagem.startswith("CONCLUIDO:"):
            fw_id = mensagem.split(":")[1]
            if addr in clientes_ativos:
                clientes_ativos[addr]["status"] = "Atualizado"
                print(f"\n[CONFIRMAÇÃO] Cliente {addr} baixou com SUCESSO o firmware {fw_id}!")
                verificar_sucesso_geral()

def verificar_sucesso_geral():
    """ Valida se 100% dos clientes obrigatórios mudaram o status para 'Atualizado' """
    todos_atualizados = all(c["status"] == "Atualizado" for c in clientes_ativos.values())
    if todos_atualizados and len(clientes_ativos) == MIN_CLIENTES_OBRIGATORIO:
        print("\n" + "="*60)
        print("[SUCESSO GERAL] Todos os clientes da rede baixaram e validaram o arquivo!")
        print("="*60 + "\n")

def menu_transmissao():
    """ Interface de linha de comando que roda na Thread Principal """
    sock_stream = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock_stream.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)

    while True:
        input("\nPressione ENTER para verificar o painel de controle...\n")
        qtd_atual = len(clientes_ativos)
        
        print(f"=== PAINEL STREAMING MULTICAST ({MULTICAST_GRUPO}) ===")
        print(f"Ativos no momento: {qtd_atual} | Mínimo Exigido: {MIN_CLIENTES_OBRIGATORIO}")
        
        # TRAVA DE SEGURANÇA: Bloqueia a transmissão se o quórum exato não for atingido
        if qtd_atual != MIN_CLIENTES_OBRIGATORIO:
            print(f"[BLOQUEADO] O streaming só inicializa com EXATAMENTE {MIN_CLIENTES_OBRIGATORIO} clientes.")
            continue
            
        print("1 - Transmitir Firmware para SENSORES (FW_SENSOR_TEMP_V2)")
        print("2 - Transmitir Firmware para CAMERAS (FW_CAMERA_SEG_V5)")
        opcao = input("Escolha o firmware para iniciar o streaming: ").strip()
        
        if opcao in FIRMWARES:
            fw = FIRMWARES[opcao]
            
            # ATUALIZAÇÃO DA ARQUITETURA: Servidor avisa individualmente (Unicast) para os clientes ligarem o Multicast
            print("\n[*] Enviando comando Unicast para os clientes ativarem o modo Multicast...")
            for addr_cliente in clientes_ativos.keys():
                sock_stream.sendto("LIGAR_MULTICAST".encode('utf-8'), addr_cliente)
            
            # Pequena pausa para dar tempo de os clientes fazerem o bind e entrarem no grupo
            time.sleep(1.0)
            
            for c in clientes_ativos.values():
                c["status"] = "Baixando"

            print(f"[*] Iniciando fatiamento e streaming de {fw['id']} no grupo {MULTICAST_GRUPO}...")
            
            # Transmissão seccionada em PACOTES via Multicast
            for num_pacote in range(1, TOTAL_PACOTES_FIRMWARE + 1):
                payload = f"CONFIG:{fw['id']}:{fw['tipo']}:{num_pacote}:{TOTAL_PACOTES_FIRMWARE}"
                print(f"   -> Enviando Pacote {num_pacote}/{TOTAL_PACOTES_FIRMWARE} no grupo Multicast...")
                sock_stream.sendto(payload.encode('utf-8'), (MULTICAST_GRUPO, PORTA_MULTICAST))
                time.sleep(0.7)  
                
            print("[*] Streaming finalizado. Aguardando mensagens de sucesso dos clientes...")
        else:
            print("[!] Opção inválida.")

def iniciar_servidor():
    print(f"[*] Servidor configurado para Gerenciamento em HOST = '{MULTICAST_GRUPO}'")
    threading.Thread(target=escutar_avisos_clientes, daemon=True).start()
    menu_transmissao()

if __name__ == "__main__":
    iniciar_servidor()