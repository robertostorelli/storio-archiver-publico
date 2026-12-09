import os
import sys
from pathlib import Path

# Garante que o diretório src do projeto esteja no path para as importações
sys.path.append(str(Path(__file__).resolve().parent))

try:
    import config
    import paramiko
except ImportError as e:
    print(f"Erro ao importar módulos necessários: {e}")
    sys.exit(1)

def main():
    print("=== TESTE DE CONEXÃO E EXECUÇÃO NSDCHAT SSH (REMOTO P5) ===")
    
    host = config.SSH_HOST
    port = config.SSH_PORT
    user = config.SSH_USER
    password = config.SSH_PASSWORD
    key_path = config.SSH_KEY_PATH
    
    print(f"Host configurado: {host}:{port}")
    print(f"Usuário: {user}")
    print(f"Senha: {'********' if password else '(Não configurada)'}")
    print(f"Chave Privada: {key_path if key_path else '(Não configurada)'}")
    print(f"ssh_use_sudo = {config.SSH_USE_SUDO}")
    print(f"ssh_nsdchat_path = {config.SSH_NSDCHAT_PATH}")
    print("-" * 40)
        
    print("Tentando conectar via SSH...")
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    
    try:
        key = None
        if key_path and os.path.exists(key_path):
            print(f"Carregando chave privada de {key_path}...")
            for key_class in (paramiko.RSAKey, paramiko.Ed25519Key, paramiko.ECDSAKey, paramiko.DSSKey):
                try:
                    key = key_class.from_private_key_file(key_path, password=password)
                    break
                except Exception:
                    continue

        client.connect(
            hostname=host,
            port=port,
            username=user,
            password=password,
            pkey=key,
            timeout=15
        )
        print("Conexão SSH estabelecida com sucesso!")
        
        # Constrói o comando nsdchat exatamente como o lto_writer faz
        nsdchat_cmd = config.SSH_NSDCHAT_PATH
        p5_user = config.P5_USER
        p5_password = config.P5_PASSWORD
        
        if p5_user and p5_password and config.SSH_USE_AWSOCK:
            nsdchat_cmd += f" -s awsock://{p5_user}:{p5_password}@127.0.0.1"
            
        print(f"Comando a executar no servidor: '{nsdchat_cmd}' (Execução direta sem sudo)")
        
        stdin, stdout, stderr = client.exec_command(nsdchat_cmd)
            
        commands_input = "puts [srvinfo address]\nexit\n"
        print(f"Enviando comandos Tcl para nsdchat:\n{commands_input}")
        stdin.write(commands_input)
        stdin.flush()
        
        print("Aguardando retorno do servidor...")
        stdout_str = stdout.read().decode('utf-8', errors='replace')
        stderr_str = stderr.read().decode('utf-8', errors='replace')
        exit_status = stdout.channel.recv_exit_status()
        
        print(f"Código de saída (Exit Status): {exit_status}")
        print(f"Retorno do servidor (stdout):\n--- START STDOUT ---\n{stdout_str}\n--- END STDOUT ---")
        print(f"Erros do servidor (stderr):\n--- START STDERR ---\n{stderr_str}\n--- END STDERR ---")
            
    except Exception as e:
        print(f"Erro na conexão SSH: {e}")
    finally:
        print("Encerrando sessão SSH...")
        client.close()
        print("Conexão encerrada com sucesso.")

if __name__ == "__main__":
    main()
