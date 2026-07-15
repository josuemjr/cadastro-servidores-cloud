# Guia de Instalação — Cadastro de Servidores (escola)

**Leia primeiro (instalação completa com Matrículas + 4 PCs):**  
`docs/PASSO A PASSO - Escola (servidor e clientes).txt` (na pasta raiz do projeto).

## Portas fixas

| Sistema | Porta | URL no servidor |
|---------|-------|-----------------|
| Registro de Matrículas | **8000** | http://127.0.0.1:8000/login |
| Cadastro de Servidores | **8001** | http://127.0.0.1:8001/auth/login |

Não use a porta 8000 para o Cadastro. Os atalhos dos clientes apontam sempre para **8001**.

## Instalação rápida (só Cadastro)

1. Preferência: pasta `C:\Apps\Cadastro de Servidores` (**não** OneDrive na escola).
2. Duplo clique em `Cadastro de Servidores.bat` (cria `venv` na 1ª vez).
3. Login típico: `admin` / `admin123` (troque a senha).
4. Na rede: execute como Administrador `cadastro-servidores\servico\liberar_firewall_rede.bat`.

## Escola estável (anti-erro)

- `DEBUG=false` no `.env`
- **Reload do uvicorn desligado** (não depende de `DEBUG`)
- Porta **fixa** 8001 (não pula para 8002)
- Após atualizar arquivos: use **`Reiniciar Cadastro.bat`**
- Conferência: **`Diagnostico Sistemas.bat`**

## Dia a dia no PC servidor

| Ação | Arquivo |
|------|---------|
| Ligar os dois sistemas | `Iniciar Ambos os Sistemas.vbs` |
| Só Cadastro | `Cadastro de Servidores.bat` |
| Reiniciar Cadastro (código novo / 404) | `Reiniciar Cadastro.bat` |
| Diagnóstico | `Diagnostico Sistemas.bat` |

## Clientes (só navegador)

```
http://IP-DO-SERVIDOR:8001/
http://IP-DO-SERVIDOR:8000/login
```

Ou atalhos da pasta `acesso\` + `servidor-ip.txt` com o IP.

## Serviço Windows (opcional)

Ver `cadastro-servidores/servico/LEIA-ME-SERVICO.txt`.  
Não rode serviço + `iniciar.bat` ao mesmo tempo.
