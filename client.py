import socket
import struct
import time
import sys

MULTICAST_GRUPO = '224.1.1.1'
PORTA_MULTICAST = 5007        # Porta usada estritamente para o Streaming Multicast
PORTA_AVISO = 5008            # Porta de controle Unicast do servidor

def avisar_servidor(sock, mensagem):
    """ Envia mensagens UDP de controle (Unicast) usando o socket persistente do cliente """
    sock.sendto(mensagem.encode('utf-8'), ('127.0.0.1', PORTA_AVISO))

def iniciar_cliente_multicast(tipo_dispositivo):
    # ATUALIZAÇÃO DA ARQUITETURA: Criamos o socket UDP sem dar BIND inicial
    # O sistema operacional vai atribuir uma porta de saída dinâmica e automática para o cliente
    cliente = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    
    print(f"[!] Inicializado em modo Unicast UDP Puro (Sem IP fixo de escuta).")
    print(f"[!] Perfil selecionado para este hardware: {tipo_dispositivo.upper()}")
    
    # Envia o sinal inicial Unicast para o Servidor. O servidor descobrirá a porta do cliente ao receber o pacote.
    avisar_servidor(cliente, f"ATIVO:{tipo_dispositivo}")
    
    print("[*] Registrado no servidor. Aguardando comando Unicast para inicializar o canal Multicast...")
    
    # Laço para aguardar o comando do Servidor autorizando a inicialização do Multicast
    while True:
        dados, endereco = cliente.recvfrom(1024)
        comando = dados.decode('utf-8')
        if comando == "LIGAR_MULTICAST":
            print("[!] Comando recebido! Ativando infraestrutura Multicast...")
            break

    # FECHAMENTO DO SOCKET UNICAST PARA REAPROVEITAMENTO
    # Para poder escutar na porta fixa 5007 do Multicast, reconfiguramos o socket
    cliente.close()
    
    # Configuração do Socket para recepção de Streaming Multicast
    cliente = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    cliente.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    
    # AGORA SIM É FEITO O BIND: Vincula à porta do Multicast apenas no momento do download
    cliente.bind(('', PORTA_MULTICAST))
    
    # Comando IGMP Join para autorizar o recebimento do IP de Classe D no Windows
    mreq = struct.pack("4sl", socket.inet_aton(MULTICAST_GRUPO), socket.INADDR_ANY)
    cliente.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
    
    print(f"[SUCESSO] Sintonizado e aguardando pacotes no endereço Multicast: {MULTICAST_GRUPO}")

    # Criamos um novo socket temporário de aviso apenas para mandar o ACK final via Unicast no fim
    while True:
        try:
            dados, endereco = cliente.recvfrom(1024)
            mensagem = dados.decode('utf-8')
            
            if mensagem.startswith("CONFIG:"):
                _, fw_id, fw_tipo, p_atual, p_total = mensagem.split(":")
                p_atual = int(p_atual)
                p_total = int(p_total)
                
                # Validação de Tipo (Filtro de Aplicação)
                if fw_tipo != tipo_dispositivo:
                    if p_atual == 1: 
                        print(f"\n[IGNORADO] Stream descartado. Firmware destinado a '{fw_tipo.upper()}'.")
                    continue
                
                # Imprime sequencialmente pacote por pacote baixado
                print(f"[DOWNLOAD] Pacote {p_atual:02d} baixado com sucesso!")
                time.sleep(0.1)
                
                # Notificar o servidor que o download terminou com sucesso
                if p_atual == p_total:
                    print(f"[SUCESSO] Todos os {p_total:02d} pacotes foram consolidados.")
                    print("[SISTEMA] Enviando confirmação de sucesso para o servidor...\n")
                    
                    # Abre uma conexão rápida de controle para disparar o sucesso de volta para a porta 5008
                    sock_ack = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                    sock_ack.sendto(f"CONCLUIDO:{fw_id}".encode('utf-8'), ('127.0.0.1', PORTA_AVISO))
                    sock_ack.close()
                    
        except:
            print("[X] Falha crítica no recebimento do fluxo.")
            break

if __name__ == "__main__":
    print("=== CONFIGURAÇÃO DO DISPOSITIVO IoT ===")
    print("1 - Configurar como SENSOR (Temperatura/Umidade)")
    print("2 - Configurar como CÂMERA (Segurança/Monitoramento)")
    opcao = input("Escolha o perfil deste hardware: ").strip()
    
    if opcao == "1":
        tipo = "sensor"
    elif opcao == "2":
        tipo = "camera"
    else:
        print("[!] Opção inválida. Definindo padrão como SENSOR.")
        tipo = "sensor"
        
    iniciar_cliente_multicast(tipo)