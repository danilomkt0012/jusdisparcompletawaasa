import os
import logging
import requests
import hmac
import hashlib
from datetime import datetime
import pytz
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify

# Configure logging for production
log_level = logging.INFO if os.environ.get('FLASK_ENV') == 'production' else logging.DEBUG
logging.basicConfig(level=log_level)

# Create Flask app
app = Flask(__name__)
app.secret_key = os.environ.get("SESSION_SECRET")

# Armazenamento em memória para status de transações PIX
# Em produção, isso seria um banco de dados
TRANSACTION_STATUS = {}

def clean_cpf(cpf):
    """Remove pontos, traços e espaços do CPF"""
    if not cpf:
        return cpf
    return ''.join(filter(str.isdigit, cpf))

def get_cpf_api_url(cpf):
    """Obter URL da API de CPF com token seguro"""
    cpf_api_token = "6413"
    
    # Limpar CPF removendo formatação
    clean_cpf_number = clean_cpf(cpf)
    
    return f"https://searchapi.dnnl.live/consulta?token_api={cpf_api_token}&cpf={clean_cpf_number}"

# Sample data structure for demonstration (in production this would come from a database)
SAMPLE_PERSONS = [
    {
        'id': 1,
        'name': 'Usuário',
        'age_range': '18 a 24 anos',
        'location': 'Goiás',
        'cpf_masked': '***.***.***-**',
        'processes_count': 3,
        'has_processes': True
    },
    {
        'id': 2,
        'name': 'Usuário',
        'age_range': '25 a 35 anos',
        'location': 'São Paulo',
        'cpf_masked': '***.***.***-**',
        'processes_count': 1,
        'has_processes': True
    },
    {
        'id': 3,
        'name': 'Usuário',
        'age_range': '30 a 40 anos',
        'location': 'Rio de Janeiro',
        'cpf_masked': '***.***.***-**',
        'processes_count': 0,
        'has_processes': False
    }
]

SAMPLE_PROCESSES = [
    {
        'id': 1,
        'number': '5008264-89.2023.8.09.0137',
        'tribunal': 'TJGO - Tribunal de Justiça de Goiás',
        'type': 'Ação de Cobrança',
        'status': 'Em andamento',
        'last_update': '15/01/2025',
        'parties': {
            'polo_ativo': 'USUÁRIO',
            'polo_passivo': 'USUÁRIO',
            'advogado': 'USUÁRIO'
        },
        'movements': [
            {
                'date': '15/01/2025',
                'description': 'Juntada de petição'
            },
            {
                'date': '10/01/2025',
                'description': 'Intimação das partes'
            },
            {
                'date': '05/01/2025',
                'description': 'Distribuição do processo'
            }
        ]
    }
]

OFFICIAL_DIARIES = [
    {
        'content': 'USUÁRIO POLO PASSIVO : USUÁRIO SEGREDO JUSTIÇA : NÃO PARTE INTIMADA : USUÁRIO ADVG... PARTE : 50826 GO - USUÁRIO PARTE INTIMADA : USUÁRIO...',
        'date': '15/01/2025',
        'source': 'Diário Oficial do Estado de Goiás'
    }
]

@app.route('/')
@app.route('/<cpf>')
def index(cpf=None):
    """Homepage with search functionality"""
    user_data = None
    payment_approved = request.args.get('paid', 'false').lower() == 'true'
    
    # Get current date in Brazil timezone
    brazil_tz = pytz.timezone('America/Sao_Paulo')
    current_date = datetime.now(brazil_tz)
    current_date_formatted = current_date.strftime('%d/%m/%Y')
    
    if cpf:
        # Buscar dados do CPF via API
        try:
            api_url = get_cpf_api_url(cpf)
            response = requests.get(api_url, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if 'dados' in data and len(data['dados']) > 0:
                    cpf_data = data['dados'][0]
                    user_data = {
                        'nome': cpf_data.get('NOME', ''),
                        'cpf': cpf_data.get('CPF', ''),
                        'data_nascimento': cpf_data.get('NASC', ''),
                        'nome_mae': cpf_data.get('NOME_MAE', ''),
                        'sexo': cpf_data.get('SEXO', '')
                    }
                    logging.info(f"Dados encontrados para CPF: {cpf} - Nome: {user_data['nome']}")
                else:
                    logging.warning(f"CPF não encontrado: {cpf}")
            else:
                logging.error(f"Erro na API para CPF {cpf}: {response.status_code}")
        except Exception as e:
            logging.error(f"Erro ao consultar CPF {cpf}: {str(e)}")
    
    logging.info(f"Renderizando template com user_data: {user_data}")
    return render_template('index.html', user_data=user_data, current_date=current_date_formatted, payment_approved=payment_approved)

@app.route('/search', methods=['GET', 'POST'])
def search():
    """Search page for processes and people"""
    if request.method == 'POST':
        search_term = request.form.get('search_term', '').strip()
        search_type = request.form.get('search_type', 'name')
        
        if not search_term:
            flash('Por favor, digite um termo para busca.', 'error')
            return render_template('search.html')
        
        # Filter persons based on search term
        found_persons = []
        for person in SAMPLE_PERSONS:
            if search_term.lower() in person['name'].lower():
                found_persons.append(person)
        
        return render_template('search.html', 
                             search_term=search_term,
                             persons=found_persons,
                             diaries=OFFICIAL_DIARIES if found_persons else [])
    
    return render_template('search.html')

@app.route('/person/<int:person_id>')
def person_profile(person_id):
    """Person profile page showing their processes"""
    person = None
    for p in SAMPLE_PERSONS:
        if p['id'] == person_id:
            person = p
            break
    
    if not person:
        flash('Pessoa não encontrada.', 'error')
        return redirect(url_for('index'))
    
    # Get processes for this person
    person_processes = []
    if person['has_processes']:
        person_processes = SAMPLE_PROCESSES
    
    return render_template('person_profile.html', 
                         person=person, 
                         processes=person_processes)

@app.route('/process/<int:process_id>')
def process_details(process_id):
    """Process details page"""
    process = None
    for p in SAMPLE_PROCESSES:
        if p['id'] == process_id:
            process = p
            break
    
    if not process:
        flash('Processo não encontrado.', 'error')
        return redirect(url_for('index'))
    
    return render_template('process_details.html', process=process)

@app.route('/processo')
@app.route('/processo/<cpf>')
def processo(cpf=None):
    """Página de processo com informações de pagamento"""
    user_data = None
    
    # Get current date in Brazil timezone
    brazil_tz = pytz.timezone('America/Sao_Paulo')
    current_date = datetime.now(brazil_tz)
    current_date_formatted = current_date.strftime('%d/%m/%Y')
    
    if cpf:
        # Buscar dados do CPF via API
        try:
            api_url = get_cpf_api_url(cpf)
            response = requests.get(api_url, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if 'dados' in data and len(data['dados']) > 0:
                    cpf_data = data['dados'][0]
                    user_data = {
                        'nome': cpf_data.get('NOME', ''),
                        'cpf': cpf_data.get('CPF', ''),
                        'data_nascimento': cpf_data.get('NASC', ''),
                        'nome_mae': cpf_data.get('NOME_MAE', ''),
                        'sexo': cpf_data.get('SEXO', '')
                    }
                    logging.info(f"Dados encontrados para CPF: {cpf} - Nome: {user_data['nome']}")
                else:
                    logging.warning(f"CPF não encontrado: {cpf}")
            else:
                logging.error(f"Erro na API para CPF {cpf}: {response.status_code}")
        except Exception as e:
            logging.error(f"Erro ao consultar CPF {cpf}: {str(e)}")
    
    # Verificar se o usuário pagou
    paid = request.args.get('paid', 'false').lower() == 'true'
    
    return render_template('processo.html', user_data=user_data, current_date=current_date_formatted, paid=paid, cpf=cpf)

@app.route('/checkout')
@app.route('/checkout/<cpf>')
def checkout(cpf=None):
    """Página de checkout com pagamento PIX"""
    user_data = None
    
    if cpf:
        # Buscar dados do CPF via API
        try:
            api_url = get_cpf_api_url(cpf)
            response = requests.get(api_url, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if 'dados' in data and len(data['dados']) > 0:
                    cpf_data = data['dados'][0]
                    # Gerar email dinâmico baseado no nome e CPF
                    first_name = cpf_data.get('NOME', 'cliente').split()[0].lower() if cpf_data.get('NOME') and ' ' in cpf_data.get('NOME', '') else 'cliente'
                    cpf_digits = ''.join(filter(str.isdigit, cpf_data.get('CPF', '')))
                    cpf_suffix = cpf_digits[-4:] if len(cpf_digits) >= 4 else '0000'
                    user_email = f"{first_name}{cpf_suffix}@cursodigital.com"
                    
                    user_data = {
                        'nome': cpf_data.get('NOME', ''),
                        'cpf': cpf_data.get('CPF', ''),
                        'data_nascimento': cpf_data.get('NASC', ''),
                        'nome_mae': cpf_data.get('NOME_MAE', ''),
                        'sexo': cpf_data.get('SEXO', ''),
                        'email': user_email
                    }
                    logging.info(f"Dados encontrados para CPF: {cpf} - Nome: {user_data['nome']}, Email: {user_email}")
                else:
                    logging.warning(f"CPF não encontrado: {cpf}")
            else:
                logging.error(f"Erro na API para CPF {cpf}: {response.status_code}")
        except Exception as e:
            logging.error(f"Erro ao consultar CPF {cpf}: {str(e)}")
    
    return render_template('checkout_standalone.html', user_data=user_data)


@app.route('/api/gerar-pix', methods=['POST'])
def gerar_pix():
    """Gerar PIX usando 4M Payments"""
    try:
        data = request.get_json()
        logging.info(f"Dados recebidos para PIX: {data}")
        
        # Dados do usuário com validação
        user_name = data.get('nome', '').strip()
        user_cpf = data.get('cpf', '').strip()
        user_email = data.get('email', '').strip()
        user_phone = data.get('telefone', '').strip()
        
        # Validar se temos dados mínimos
        if not user_name or user_name == '':
            user_name = 'Cliente Curso Digital'
        if not user_cpf or user_cpf == '':
            user_cpf = '00000000191'
            
        # Gerar email e telefone dinâmicos baseados no CPF
        cpf_digits = ''.join(filter(str.isdigit, user_cpf))
        if not user_email or user_email == '':
            first_name = user_name.split()[0].lower() if user_name and ' ' in user_name else 'cliente'
            cpf_suffix = cpf_digits[-4:] if len(cpf_digits) >= 4 else '0000'
            user_email = f"{first_name}{cpf_suffix}@cursodigital.com"
        
        # Gerar telefone baseado no CPF se não fornecido
        if not user_phone:
            phone_suffix = cpf_digits[-8:] if len(cpf_digits) >= 8 else '99999999'
            user_phone = f"11{phone_suffix}"
        
        logging.info(f"Dados processados - Nome: {user_name}, CPF: ***{user_cpf[-4:]}, Email: {user_email}")
        
        # Criar PIX via 4M Payments
        try:
            from four_m_gateway import create_fourm_pix
            
            logging.info("Criando PIX via 4M Payments")
            
            # Criar PIX via 4M Payments
            result = create_fourm_pix(
                customer_name=user_name,
                customer_email=user_email,
                customer_cpf=user_cpf,
                customer_phone=user_phone,
                amount=24.90,
                description="Curso Digital"
            )
            
            if result and result.get('success'):
                logging.info("4M Payments PIX criado com sucesso")
                
                # Enviar notificação Pushcut
                try:
                    pushcut_url = "https://api.pushcut.io/Bha3GspuoObBhAW8ZmRY1/notifications/VENDAS%20GERADA"
                    pushcut_data = {"input": f"PIX gerado: R$ 24,90 - {user_name} - CPF: ***{user_cpf[-4:]}"}
                    requests.post(pushcut_url, json=pushcut_data, timeout=5)
                    logging.info("📱 Notificação Pushcut enviada")
                except Exception as pushcut_error:
                    logging.warning(f"⚠️ Erro Pushcut: {pushcut_error}")
                
                return jsonify(result)
            else:
                error_msg = result.get('error', 'Erro desconhecido') if result else 'Falha na criação do PIX'
                logging.error(f"4M Payments falhou: {error_msg}")
                return jsonify({
                    "success": False,
                    "error": f"Erro 4M Payments: {error_msg}"
                }), 500
                
        except Exception as e:
            logging.error(f"Erro 4M Payments: {str(e)}")
            return jsonify({
                "success": False,
                "error": f"Erro no gateway 4M Payments: {str(e)}"
            }), 500
            
    except Exception as e:
        logging.error(f"Erro geral PIX: {str(e)}")
        return jsonify({
            "success": False,
            "error": "Erro ao processar pagamento. Tente novamente."
        }), 500


@app.route('/api/gerar-pix-4m', methods=['POST'])
def gerar_pix_4m():
    """Gerar PIX usando 4M Payments"""
    try:
        data = request.get_json()
        logging.info(f"Dados recebidos para PIX 4M: {data}")
        
        # Dados do usuário
        user_name = data.get('nome', '').strip()
        user_cpf = data.get('cpf', '').strip()
        user_email = data.get('email', '').strip()
        user_phone = data.get('telefone', '').strip()
        
        # Validar dados mínimos
        if not user_name:
            user_name = 'Cliente Curso Digital'
        if not user_cpf:
            user_cpf = '00000000191'
        
        # Gerar email e telefone dinâmicos se não fornecidos
        cpf_digits = ''.join(filter(str.isdigit, user_cpf))
        if not user_email:
            first_name = user_name.split()[0].lower() if ' ' in user_name else 'cliente'
            cpf_suffix = cpf_digits[-4:] if len(cpf_digits) >= 4 else '0000'
            user_email = f"{first_name}{cpf_suffix}@cursodigital.com"
        
        if not user_phone:
            phone_suffix = cpf_digits[-8:] if len(cpf_digits) >= 8 else '99999999'
            user_phone = f"11{phone_suffix}"
        
        logging.info(f"Dados 4M processados - Nome: {user_name}, CPF: ***{user_cpf[-4:]}")
        
        # Criar PIX via 4M Payments
        from four_m_gateway import create_fourm_pix
        
        result = create_fourm_pix(
            customer_name=user_name,
            customer_email=user_email,
            customer_cpf=user_cpf,
            customer_phone=user_phone,
            amount=24.90,
            description="Curso Digital"
        )
        
        if result.get('success'):
            logging.info(f"✅ PIX 4M criado: {result.get('transaction_id')}")
            
            # Enviar notificação Pushcut
            try:
                pushcut_url = "https://api.pushcut.io/Bha3GspuoObBhAW8ZmRY1/notifications/VENDAS%20GERADA"
                pushcut_data = {"input": f"PIX gerado: R$ 24,90 - {user_name} - CPF: ***{user_cpf[-4:]}"}
                requests.post(pushcut_url, json=pushcut_data, timeout=5)
                logging.info("📱 Notificação Pushcut enviada")
            except Exception as pushcut_error:
                logging.warning(f"⚠️ Erro Pushcut: {pushcut_error}")
            
            return jsonify(result), 200
        else:
            logging.error(f"❌ Erro 4M: {result.get('error')}")
            return jsonify(result), 400
            
    except Exception as e:
        logging.error(f"Erro ao criar PIX 4M: {str(e)}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@app.route('/api/verificar-status-4m/<transaction_id>', methods=['GET'])
def verificar_status_4m(transaction_id):
    """Verificar status de pagamento 4M Payments"""
    try:
        logging.info(f"Verificando status 4M: {transaction_id}")
        
        from four_m_gateway import check_fourm_status
        
        result = check_fourm_status(transaction_id)
        
        if result.get('success'):
            status = result.get('status')
            logging.info(f"✅ Status 4M: {status}")
            return jsonify(result), 200
        else:
            logging.error(f"❌ Erro ao verificar 4M: {result.get('error')}")
            return jsonify(result), 400
            
    except Exception as e:
        logging.error(f"Erro ao verificar status 4M: {str(e)}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@app.route('/api/gerar-pix-blackcat', methods=['POST'])
def gerar_pix_blackcat():
    """Gerar PIX usando BlackCat Pagamentos"""
    try:
        data = request.get_json()
        logging.info(f"Dados recebidos para PIX BlackCat: {data}")
        
        # Dados do usuário
        user_name = data.get('nome', '').strip()
        user_cpf = data.get('cpf', '').strip()
        user_email = data.get('email', '').strip()
        user_phone = data.get('telefone', '').strip()
        
        # Validar dados mínimos
        if not user_name:
            user_name = 'Cliente Curso Digital'
        if not user_cpf:
            user_cpf = '00000000191'
        
        # Gerar email e telefone dinâmicos se não fornecidos
        cpf_digits = ''.join(filter(str.isdigit, user_cpf))
        if not user_email:
            first_name = user_name.split()[0].lower() if ' ' in user_name else 'cliente'
            cpf_suffix = cpf_digits[-4:] if len(cpf_digits) >= 4 else '0000'
            user_email = f"{first_name}{cpf_suffix}@cursodigital.com"
        
        if not user_phone:
            phone_suffix = cpf_digits[-8:] if len(cpf_digits) >= 8 else '99999999'
            user_phone = f"11{phone_suffix}"
        
        logging.info(f"Dados BlackCat processados - Nome: {user_name}, CPF: ***{user_cpf[-4:]}")
        
        # Criar PIX via BlackCat Pagamentos
        from blackcat_gateway import create_blackcat_pix
        
        # Converter valor de reais para centavos (R$ 24,90 = 2490 centavos)
        amount_cents = int(24.90 * 100)
        
        result = create_blackcat_pix(
            customer_name=user_name,
            customer_email=user_email,
            customer_cpf=user_cpf,
            customer_phone=user_phone,
            amount_cents=amount_cents,
            description="Curso Digital"
        )
        
        if result.get('success'):
            transaction_id = result.get('transaction_id')
            logging.info(f"✅ PIX BlackCat criado: {transaction_id}")
            
            TRANSACTION_STATUS[transaction_id] = {
                'transaction_id': transaction_id,
                'status': 'PENDING',
                'paid': False,
                'amount': amount_cents,
                'cpf': user_cpf,
                'created_at': datetime.now().isoformat(),
                'paid_at': None
            }
            logging.info(f"💾 Transação salva no armazenamento local: {transaction_id}")
            
            # Enviar notificação Pushcut
            try:
                pushcut_url = "https://api.pushcut.io/Bha3GspuoObBhAW8ZmRY1/notifications/VENDAS%20GERADA"
                pushcut_data = {"input": f"PIX gerado: R$ 24,90 - {user_name} - CPF: ***{user_cpf[-4:]}"}
                pushcut_response = requests.post(pushcut_url, json=pushcut_data, timeout=5)
                logging.info(f"📱 Notificação Pushcut enviada: {pushcut_response.status_code}")
            except Exception as pushcut_error:
                logging.warning(f"⚠️ Erro ao enviar notificação Pushcut: {pushcut_error}")
            
            return jsonify(result), 200
        else:
            logging.error(f"❌ Erro BlackCat: {result.get('error')}")
            return jsonify(result), 400
            
    except Exception as e:
        logging.error(f"Erro ao criar PIX BlackCat: {str(e)}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@app.route('/api/verificar-status-blackcat/<transaction_id>', methods=['GET'])
def verificar_status_blackcat(transaction_id):
    """Verificar status de pagamento BlackCat Pagamentos - Usando armazenamento local"""
    try:
        logging.info(f"Verificando status BlackCat (local): {transaction_id}")
        
        if transaction_id in TRANSACTION_STATUS:
            tx_data = TRANSACTION_STATUS[transaction_id]
            status = tx_data.get('status', 'PENDING')
            paid = tx_data.get('paid', False)
            
            logging.info(f"✅ Status local: {status} - Pago: {paid}")
            
            return jsonify({
                "success": True,
                "transaction_id": transaction_id,
                "status": status,
                "paid": paid,
                "amount": tx_data.get('amount'),
                "paid_at": tx_data.get('paid_at')
            }), 200
        else:
            logging.warning(f"⚠️ Transação não encontrada localmente: {transaction_id}")
            return jsonify({
                "success": True,
                "transaction_id": transaction_id,
                "status": "PENDING",
                "paid": False
            }), 200
            
    except Exception as e:
        logging.error(f"Erro ao verificar status BlackCat: {str(e)}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@app.route('/api/webhook/blackcat', methods=['POST'])
def webhook_blackcat():
    """Webhook para receber notificações de pagamento da BlackCat"""
    try:
        payload = request.get_json() or {}
        logging.info(f"🔔 Webhook BlackCat recebido: {payload}")
        
        transaction_id = payload.get('transactionId') or payload.get('transaction_id') or payload.get('id')
        status = payload.get('status', '').upper()
        
        if transaction_id:
            paid = status in ['PAID', 'COMPLETED', 'APPROVED', 'CONFIRMED']
            
            if transaction_id in TRANSACTION_STATUS:
                TRANSACTION_STATUS[transaction_id]['status'] = status
                TRANSACTION_STATUS[transaction_id]['paid'] = paid
                if paid:
                    TRANSACTION_STATUS[transaction_id]['paid_at'] = datetime.now().isoformat()
                logging.info(f"✅ Webhook: Transação {transaction_id} atualizada - Status: {status} - Pago: {paid}")
            else:
                TRANSACTION_STATUS[transaction_id] = {
                    'transaction_id': transaction_id,
                    'status': status,
                    'paid': paid,
                    'paid_at': datetime.now().isoformat() if paid else None
                }
                logging.info(f"✅ Webhook: Nova transação {transaction_id} registrada - Status: {status}")
        
        return jsonify({"success": True, "message": "Webhook recebido"}), 200
        
    except Exception as e:
        logging.error(f"❌ Erro no webhook BlackCat: {str(e)}")
        return jsonify({"success": True, "message": "Webhook recebido"}), 200


@app.route('/api/simular-pagamento/<transaction_id>', methods=['POST'])
def simular_pagamento(transaction_id):
    """Endpoint para simular pagamento (apenas para testes)"""
    try:
        logging.info(f"🧪 Simulando pagamento: {transaction_id}")
        
        if transaction_id in TRANSACTION_STATUS:
            TRANSACTION_STATUS[transaction_id]['status'] = 'PAID'
            TRANSACTION_STATUS[transaction_id]['paid'] = True
            TRANSACTION_STATUS[transaction_id]['paid_at'] = datetime.now().isoformat()
            logging.info(f"✅ Pagamento simulado: {transaction_id}")
            return jsonify({
                "success": True,
                "message": "Pagamento simulado com sucesso",
                "transaction_id": transaction_id
            }), 200
        else:
            TRANSACTION_STATUS[transaction_id] = {
                'transaction_id': transaction_id,
                'status': 'PAID',
                'paid': True,
                'paid_at': datetime.now().isoformat()
            }
            logging.info(f"✅ Pagamento simulado (nova transação): {transaction_id}")
            return jsonify({
                "success": True,
                "message": "Pagamento simulado com sucesso",
                "transaction_id": transaction_id
            }), 200
            
    except Exception as e:
        logging.error(f"❌ Erro ao simular pagamento: {str(e)}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


def calculate_crc16(data):
    """Calcular CRC16-CCITT para código PIX"""
    crc = 0xFFFF
    for byte in data.encode('utf-8'):
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = (crc << 1) ^ 0x1021
            else:
                crc <<= 1
            crc &= 0xFFFF
    return f"{crc:04X}"

def create_real_qr_code(text):
    """Criar QR Code real usando biblioteca qrcode"""
    try:
        import qrcode as qr_lib
        import io
        import base64
        
        # Criar QR Code usando função make diretamente
        img = qr_lib.make(text)
        
        # Converter para base64
        buffer = io.BytesIO()
        img.save(buffer, format='PNG')
        buffer.seek(0)
        img_data = buffer.getvalue()
        img_base64 = base64.b64encode(img_data).decode()
        
        return f"data:image/png;base64,{img_base64}"
        
    except ImportError:
        # Fallback para SVG se qrcode não disponível
        return create_svg_qr_fallback(text)

def create_svg_qr_fallback(text):
    """Criar QR Code SVG quando biblioteca não está disponível"""
    import hashlib
    
    # Usar hash para criar padrão visual
    hash_obj = hashlib.md5(text.encode())
    hex_dig = hash_obj.hexdigest()
    
    # Criar padrão de quadrados baseado no hash
    size = 200
    block_size = 8
    blocks_per_row = size // block_size
    
    svg_blocks = []
    for i in range(0, len(hex_dig), 2):
        if i // 2 >= blocks_per_row * blocks_per_row:
            break
        hex_val = int(hex_dig[i:i+2], 16)
        if hex_val > 127:  # Se valor for alto, desenhar bloco preto
            row = (i // 2) // blocks_per_row
            col = (i // 2) % blocks_per_row
            x = col * block_size
            y = row * block_size
            svg_blocks.append(f'<rect x="{x}" y="{y}" width="{block_size}" height="{block_size}" fill="black"/>')
    
    blocks_str = ''.join(svg_blocks)
    
    svg = f"""data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {size} {size}' width='{size}' height='{size}'%3E
    %3Crect width='{size}' height='{size}' fill='white'/%3E
    {blocks_str.replace('<', '%3C').replace('>', '%3E').replace('"', '%22')}
    %3Ctext x='100' y='15' text-anchor='middle' font-size='10' font-family='Arial'%3EPIX R%24 29%2C90%3C/text%3E
    %3C/svg%3E"""
    
    return svg

# Armazenar timestamps dos pagamentos criados
payment_timestamps = {}



@app.route('/api/verificar-pagamento/<transaction_hash>')
def verificar_pagamento(transaction_hash):
    """Verificar status do pagamento PIX usando 4M Payments"""
    try:
        import time
        current_time = time.time()
        
        # Se não temos o timestamp deste pagamento, armazenar
        if transaction_hash not in payment_timestamps:
            payment_timestamps[transaction_hash] = current_time
        
        # Calcular idade do pagamento para logs
        payment_age = current_time - payment_timestamps[transaction_hash]
        
        # 4M Payments: verificação de status
        try:
            from four_m_gateway import check_fourm_status
            
            logging.info(f"Verificando status 4M Payments: {transaction_hash}")
            
            result = check_fourm_status(transaction_hash)
            
            if result.get('success'):
                status = result.get('status', 'pending')
                paid = status in ['paid', 'completed', 'approved']
                
                logging.info(f"Status 4M Payments verificado: {status} - Pago: {paid}")
                
                return jsonify({
                    'success': True,
                    'status': status,
                    'paid': paid,
                    'provider': '4M Payments',
                    'transaction_hash': transaction_hash,
                    'message': 'Pagamento confirmado!' if paid else 'Aguardando pagamento...'
                })
            else:
                logging.warning(f"Erro ao verificar pagamento 4M: {result.get('error')}")
                return jsonify({
                    'success': True,
                    'status': 'pending',
                    'paid': False,
                    'provider': '4M Payments',
                    'transaction_hash': transaction_hash,
                    'message': 'Verificando pagamento...'
                })
            
        except Exception as e:
            logging.error(f"Erro ao verificar pagamento 4M: {str(e)}")
            return jsonify({
                'success': True,
                'status': 'pending',
                'paid': False,
                'provider': '4M Payments',
                'transaction_hash': transaction_hash,
                'message': 'Verificando pagamento...'
            })
            
    except Exception as e:
        logging.error(f"Erro ao verificar pagamento: {str(e)}")
        return jsonify({
            'success': True,
            'status': 'pending',
            'paid': False,
            'message': 'Verificando pagamento...',
            'note': 'Sistema processando verificação',
            'provider': 'Sistema de Fallback'
        })

@app.route('/consulta-processual')
def consulta_processual():
    """Direct route to match JusBrasil URL structure"""
    return redirect(url_for('search'))


# ==================== SPC Brasil Routes ====================

@app.route('/spc')
@app.route('/spc/<cpf>')
def spc_home(cpf=None):
    """SPC Brasil home page with CPF consultation"""
    user_data = None
    cpf_formatted = None
    cpf_clean = None
    
    brazil_tz = pytz.timezone('America/Sao_Paulo')
    current_date = datetime.now(brazil_tz)
    current_date_formatted = current_date.strftime('%d/%m/%Y')
    
    if cpf:
        cpf_clean = clean_cpf(cpf)
        cpf_formatted = f"{cpf_clean[:3]}.{cpf_clean[3:6]}.{cpf_clean[6:9]}-{cpf_clean[9:]}" if len(cpf_clean) == 11 else cpf_clean
        
        try:
            api_url = get_cpf_api_url(cpf)
            response = requests.get(api_url, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if 'dados' in data and len(data['dados']) > 0:
                    cpf_data = data['dados'][0]
                    birth_date = cpf_data.get('NASC', '')
                    user_data = {
                        'nome': cpf_data.get('NOME', ''),
                        'cpf': cpf_data.get('CPF', ''),
                        'data_nascimento': birth_date,
                        'nome_mae': cpf_data.get('NOME_MAE', ''),
                        'sexo': 'Masculino' if cpf_data.get('SEXO') == 'MASCULINO' else ('Feminino' if cpf_data.get('SEXO') == 'FEMININO' else cpf_data.get('SEXO', ''))
                    }
                    logging.info(f"SPC - Dados encontrados para CPF: {cpf} - Nome: {user_data['nome']}")
        except Exception as e:
            logging.error(f"SPC - Erro ao consultar CPF {cpf}: {str(e)}")
    
    return render_template('spc_home.html', 
                          user_data=user_data, 
                          cpf_formatted=cpf_formatted,
                          cpf_clean=cpf_clean or '',
                          current_date=current_date_formatted)


@app.route('/spc/multa/<cpf>')
def spc_multa(cpf):
    """SPC Brasil penalty page for late payment"""
    user_data = None
    cpf_clean = clean_cpf(cpf)
    cpf_formatted = f"{cpf_clean[:3]}.{cpf_clean[3:6]}.{cpf_clean[6:9]}-{cpf_clean[9:]}" if len(cpf_clean) == 11 else cpf_clean
    
    brazil_tz = pytz.timezone('America/Sao_Paulo')
    current_date = datetime.now(brazil_tz)
    current_date_formatted = current_date.strftime('%d/%m/%Y')
    
    if cpf:
        try:
            api_url = get_cpf_api_url(cpf)
            response = requests.get(api_url, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if 'dados' in data and len(data['dados']) > 0:
                    cpf_data = data['dados'][0]
                    user_data = {
                        'nome': cpf_data.get('NOME', ''),
                        'cpf': cpf_data.get('CPF', ''),
                        'data_nascimento': cpf_data.get('NASC', ''),
                        'nome_mae': cpf_data.get('NOME_MAE', ''),
                        'sexo': cpf_data.get('SEXO', '')
                    }
                    logging.info(f"SPC Multa - Dados encontrados para CPF: {cpf} - Nome: {user_data['nome']}")
        except Exception as e:
            logging.error(f"SPC Multa - Erro ao consultar CPF {cpf}: {str(e)}")
    
    return render_template('spc_multa.html',
                          user_data=user_data,
                          cpf_formatted=cpf_formatted,
                          cpf_clean=cpf_clean or '',
                          current_date=current_date_formatted)


@app.route('/spc/checkout/<cpf>')
def spc_checkout(cpf):
    """SPC Brasil checkout page with PIX payment"""
    user_data = None
    cpf_clean = clean_cpf(cpf)
    user_name = 'Cliente'
    first_name = 'CLIENTE'
    
    if cpf:
        try:
            api_url = get_cpf_api_url(cpf)
            response = requests.get(api_url, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if 'dados' in data and len(data['dados']) > 0:
                    cpf_data = data['dados'][0]
                    user_name = cpf_data.get('NOME', 'Cliente')
                    first_name = user_name.split()[0].upper() if user_name else 'CLIENTE'
                    logging.info(f"SPC Checkout - Dados encontrados para CPF: {cpf} - Nome: {user_name}")
        except Exception as e:
            logging.error(f"SPC Checkout - Erro ao consultar CPF {cpf}: {str(e)}")
    
    return render_template('spc_checkout.html',
                          cpf=cpf_clean,
                          user_name=user_name,
                          first_name=first_name)


@app.route('/spc/multa/checkout/<cpf>')
def spc_multa_checkout(cpf):
    """SPC Brasil penalty checkout page with PIX payment"""
    cpf_clean = clean_cpf(cpf)
    user_name = 'Cliente'
    first_name = 'CLIENTE'
    
    if cpf:
        try:
            api_url = get_cpf_api_url(cpf)
            response = requests.get(api_url, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if 'dados' in data and len(data['dados']) > 0:
                    cpf_data = data['dados'][0]
                    user_name = cpf_data.get('NOME', 'Cliente')
                    first_name = user_name.split()[0].upper() if user_name else 'CLIENTE'
                    logging.info(f"SPC Multa Checkout - Dados encontrados para CPF: {cpf} - Nome: {user_name}")
        except Exception as e:
            logging.error(f"SPC Multa Checkout - Erro ao consultar CPF {cpf}: {str(e)}")
    
    return render_template('spc_multa_checkout.html',
                          cpf=cpf_clean,
                          user_name=user_name,
                          first_name=first_name)


@app.route('/api/multa-gerar-pix', methods=['POST'])
def multa_gerar_pix():
    """Generate PIX for penalty flow using BlackCat (R$ 47.90)"""
    try:
        data = request.get_json()
        nome = data.get('nome', 'Cliente')
        cpf = data.get('cpf', '')
        email = data.get('email', '')
        telefone = data.get('telefone', '')
        
        cpf_clean = clean_cpf(cpf)
        telefone_clean = ''.join(filter(str.isdigit, telefone))
        
        logging.info(f"Gerando PIX Multa para CPF: {cpf_clean}, Nome: {nome}")
        
        from blackcat_gateway import create_blackcat_pix
        result = create_blackcat_pix(
            customer_name=nome,
            customer_email=email,
            customer_cpf=cpf_clean,
            customer_phone=telefone_clean,
            amount_cents=4790,
            description="Curso digital"
        )
        
        if result.get('success'):
            logging.info(f"PIX Multa gerado com sucesso - Transaction: {result.get('transaction_hash')}")
            
            # Enviar notificação Pushcut
            try:
                pushcut_url = "https://api.pushcut.io/Bha3GspuoObBhAW8ZmRY1/notifications/VENDAS%20GERADA"
                pushcut_data = {"input": f"PIX Multa gerado: R$ 47,90 - {nome} - CPF: ***{cpf_clean[-4:]}"}
                requests.post(pushcut_url, json=pushcut_data, timeout=5)
                logging.info("📱 Notificação Pushcut enviada (Multa)")
            except Exception as pushcut_error:
                logging.warning(f"⚠️ Erro Pushcut: {pushcut_error}")
        else:
            logging.error(f"Erro ao gerar PIX Multa: {result.get('error')}")
        
        return jsonify(result)
        
    except Exception as e:
        logging.error(f"Erro ao gerar PIX Multa: {str(e)}")
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/multa-verificar-pagamento/<transaction_hash>')
def multa_verificar_pagamento(transaction_hash):
    """Verify penalty payment status using BlackCat"""
    try:
        from blackcat_gateway import check_blackcat_status
        result = check_blackcat_status(transaction_hash)
        return jsonify(result)
    except Exception as e:
        logging.error(f"Erro ao verificar pagamento Multa: {str(e)}")
        return jsonify({'success': False, 'error': str(e)})


@app.route('/api/spc-gerar-pix', methods=['POST'])
def spc_gerar_pix():
    """Generate PIX for SPC Brasil flow using BlackCat (R$ 101.03)"""
    try:
        data = request.get_json()
        logging.info(f"SPC PIX - Dados recebidos: {data}")
        
        user_name = data.get('nome', '').strip()
        user_cpf = data.get('cpf', '').strip()
        user_email = data.get('email', '').strip()
        user_phone = data.get('telefone', '').strip()
        
        if not user_name:
            user_name = 'Cliente SPC'
        if not user_cpf:
            user_cpf = '00000000191'
        
        cpf_digits = ''.join(filter(str.isdigit, user_cpf))
        if not user_email:
            first_name = user_name.split()[0].lower() if ' ' in user_name else 'cliente'
            cpf_suffix = cpf_digits[-4:] if len(cpf_digits) >= 4 else '0000'
            user_email = f"{first_name}{cpf_suffix}@spcbrasil.com"
        
        if not user_phone:
            phone_suffix = cpf_digits[-8:] if len(cpf_digits) >= 8 else '99999999'
            user_phone = f"11{phone_suffix}"
        
        if len(user_phone.replace(' ', '').replace('-', '').replace('(', '').replace(')', '')) != 11:
            return jsonify({
                "success": False,
                "error": "Telefone deve ter 11 dígitos"
            }), 400
        
        logging.info(f"SPC PIX - Nome: {user_name}, Email: {user_email}")
        
        from blackcat_gateway import create_blackcat_pix
        
        amount_cents = 10103
        
        result = create_blackcat_pix(
            customer_name=user_name,
            customer_email=user_email,
            customer_cpf=user_cpf,
            customer_phone=user_phone,
            amount_cents=amount_cents,
            description="Curso digital"
        )
        
        if result.get('success'):
            logging.info(f"SPC PIX criado com sucesso: {result.get('transaction_id')}")
            
            # Enviar notificação Pushcut
            try:
                pushcut_url = "https://api.pushcut.io/Bha3GspuoObBhAW8ZmRY1/notifications/VENDAS%20GERADA"
                pushcut_data = {"input": f"PIX SPC gerado: R$ 101,03 - {user_name} - CPF: ***{user_cpf[-4:]}"}
                requests.post(pushcut_url, json=pushcut_data, timeout=5)
                logging.info("📱 Notificação Pushcut enviada (SPC)")
            except Exception as pushcut_error:
                logging.warning(f"⚠️ Erro Pushcut: {pushcut_error}")
            
            return jsonify({
                "success": True,
                "transaction_hash": result.get('transaction_id'),
                "pix_code": result.get('pix_code'),
                "qr_code": result.get('qrcode_base64'),
                "provider": "BlackCat"
            })
        else:
            logging.error(f"SPC PIX erro: {result.get('error')}")
            return jsonify({
                "success": False,
                "error": result.get('error', 'Erro ao gerar PIX')
            }), 500
            
    except Exception as e:
        logging.error(f"SPC PIX erro geral: {str(e)}")
        return jsonify({
            "success": False,
            "error": "Erro interno do servidor"
        }), 500


@app.route('/api/spc-verificar-pagamento/<transaction_hash>')
def spc_verificar_pagamento(transaction_hash):
    """Check payment status for SPC Brasil flow using BlackCat"""
    try:
        logging.info(f"SPC - Verificando pagamento BlackCat: {transaction_hash}")
        
        from blackcat_gateway import check_blackcat_status
        
        result = check_blackcat_status(transaction_hash)
        
        if result.get('success'):
            status = result.get('status', 'pending')
            paid = result.get('paid', False)
            
            logging.info(f"SPC - Status BlackCat: {status} - Pago: {paid}")
            
            return jsonify({
                'success': True,
                'status': status,
                'paid': paid,
                'provider': 'BlackCat',
                'transaction_hash': transaction_hash,
                'message': 'Pagamento confirmado!' if paid else 'Aguardando pagamento...'
            })
        else:
            logging.warning(f"SPC - Erro verificar BlackCat: {result.get('error')}")
            return jsonify({
                'success': True,
                'status': 'pending',
                'paid': False,
                'provider': 'BlackCat',
                'transaction_hash': transaction_hash,
                'message': 'Verificando pagamento...'
            })
            
    except Exception as e:
        logging.error(f"SPC - Erro verificar pagamento: {str(e)}")
        return jsonify({
            'success': True,
            'status': 'pending',
            'paid': False,
            'message': 'Verificando pagamento...'
        })


@app.errorhandler(404)
def not_found(error):
    return render_template('index.html'), 404

@app.errorhandler(500)
def server_error(error):
    return render_template('index.html'), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
