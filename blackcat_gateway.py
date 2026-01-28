"""
BlackCat Pagamentos Gateway Integration
Módulo para integração com API BlackCat Pagamentos para geração de PIX
"""

import os
import logging
import requests
import io
import base64
from typing import Optional

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class BlackCatPaymentsGateway:
    """Gateway para integração com BlackCat Pagamentos"""
    
    def __init__(self):
        self.api_key = os.environ.get("BLACKCAT_API_KEY")
        if not self.api_key:
            raise ValueError("BLACKCAT_API_KEY não configurado nas variáveis de ambiente")
        
        self.base_url = "https://api.blackcatpagamentos.online/api"
        
        logger.info("✅ BlackCat Payments Gateway inicializado")
        logger.info(f"✅ Base URL: {self.base_url}")
    
    def create_pix(
        self,
        customer_name: str,
        customer_email: str,
        customer_cpf: str,
        customer_phone: str,
        amount_cents: int,
        description: str
    ) -> dict:
        """
        Cria uma transação PIX via BlackCat Pagamentos
        
        Args:
            customer_name: Nome do cliente
            customer_email: Email do cliente
            customer_cpf: CPF do cliente (apenas números)
            customer_phone: Telefone do cliente (apenas números)
            amount_cents: Valor em centavos (ex: 500 para R$ 5,00)
            description: Descrição do produto/serviço
        
        Returns:
            dict: {
                "success": bool,
                "transaction_id": int,
                "pix_code": str (código copia e cola),
                "qrcode_base64": str (imagem QR code em base64),
                "amount": int,
                "status": str,
                "expiration_date": str
            }
        """
        try:
            # Limpar CPF e telefone removendo formatação
            clean_cpf = ''.join(filter(str.isdigit, customer_cpf))
            clean_phone = ''.join(filter(str.isdigit, customer_phone))
            
            # Garantir que amount_cents é inteiro
            amount_cents = int(amount_cents)
            
            logger.info(f"🚀 Criando PIX BlackCat - Cliente: {customer_name}")
            logger.info(f"💰 Valor: R$ {amount_cents/100:.2f} ({amount_cents} centavos)")
            logger.info(f"📄 CPF: ***{clean_cpf[-4:]}")
            
            # Preparar payload seguindo a estrutura da API BlackCat
            payload = {
                "amount": amount_cents,
                "currency": "BRL",
                "paymentMethod": "pix",
                "items": [
                    {
                        "title": description,
                        "quantity": 1,
                        "tangible": False
                    }
                ],
                "customer": {
                    "name": customer_name,
                    "email": customer_email,
                    "phone": clean_phone,
                    "document": {
                        "number": clean_cpf,
                        "type": "cpf"
                    }
                },
                "pix": {
                    "expiresInDays": 2
                },
                "metadata": f"Consulta CPF {clean_cpf[-4:]}",
                "externalRef": f"CONSULTA-{clean_cpf[-6:]}"
            }
            
            # Headers com X-API-Key
            headers = {
                "Content-Type": "application/json",
                "X-API-Key": self.api_key
            }
            
            # Fazer requisição
            url = f"{self.base_url}/sales/create-sale"
            logger.info(f"🔄 POST {url}")
            
            response = requests.post(url, json=payload, headers=headers, timeout=30)
            
            logger.info(f"📡 BlackCat Response: HTTP {response.status_code}")
            
            if response.status_code in [200, 201]:
                response_data = response.json()
                
                # Log da resposta (limitado)
                logger.info(f"📡 BlackCat Response: {str(response_data)[:200]}...")
                
                # Verificar se a resposta foi bem sucedida
                if response_data.get("success"):
                    data = response_data.get("data", {})
                    transaction_id = data.get("transactionId")
                    status = data.get("status", "PENDING")
                    payment_data = data.get("paymentData", {})
                    pix_code = payment_data.get("copyPaste", "") or payment_data.get("qrCode", "")
                    expiration_date = payment_data.get("expiresAt", "")
                    invoice_url = data.get("invoiceUrl", "")
                    
                    logger.info(f"✅ PIX BlackCat criado - ID: {transaction_id}")
                    logger.info(f"✅ Status: {status}")
                    logger.info(f"✅ PIX Code: {len(pix_code)} caracteres")
                    logger.info(f"✅ Expira em: {expiration_date}")
                    logger.info(f"✅ Invoice URL: {invoice_url}")
                    
                    # Gerar QR Code a partir do código copia e cola
                    qrcode_base64 = ""
                    if pix_code:
                        qrcode_base64 = self._generate_qrcode(pix_code)
                        if not qrcode_base64:
                            logger.warning("⚠️ QR Code não pôde ser gerado, frontend usará fallback")
                    
                    return {
                        "success": True,
                        "transaction_id": str(transaction_id),
                        "pix_code": pix_code,
                        "qrcode_base64": qrcode_base64 if qrcode_base64 else None,
                        "amount": data.get("amount"),
                        "status": status,
                        "expiration_date": expiration_date,
                        "invoice_url": invoice_url,
                        "raw_response": response_data
                    }
                else:
                    error_msg = f"API retornou success=false: {response_data}"
                    logger.error(f"❌ {error_msg}")
                    return {
                        "success": False,
                        "error": error_msg
                    }
            else:
                error_msg = f"Erro HTTP {response.status_code}: {response.text}"
                logger.error(f"❌ {error_msg}")
                
                return {
                    "success": False,
                    "error": error_msg,
                    "status_code": response.status_code
                }
        
        except requests.exceptions.RequestException as e:
            error_msg = f"Erro de requisição: {str(e)}"
            logger.error(f"❌ {error_msg}")
            return {
                "success": False,
                "error": error_msg
            }
        
        except Exception as e:
            error_msg = f"Erro inesperado: {str(e)}"
            logger.error(f"❌ {error_msg}")
            return {
                "success": False,
                "error": error_msg
            }
    
    def check_status(self, transaction_id: str) -> dict:
        """
        Verifica o status de uma transação PIX
        
        Args:
            transaction_id: ID da transação
        
        Returns:
            dict: {
                "success": bool,
                "transaction_id": str,
                "status": str,
                "paid": bool,
                "amount": int,
                "paid_at": str (opcional)
            }
        """
        try:
            logger.info(f"🔍 Verificando status BlackCat: {transaction_id}")
            
            # Endpoint para verificar status
            url = f"{self.base_url}/sales/status/{transaction_id}"
            
            headers = {
                "Content-Type": "application/json",
                "X-API-Key": self.api_key
            }
            
            response = requests.get(url, headers=headers, timeout=30)
            
            if response.status_code == 200:
                response_data = response.json()
                
                if response_data.get("success"):
                    data = response_data.get("data", {})
                    status = data.get("status", "PENDING")
                    paid_at = data.get("paidAt")
                    
                    # Status pode ser: PENDING, PAID, EXPIRED, CANCELLED, etc.
                    paid = status in ["PAID", "COMPLETED", "APPROVED", "paid", "completed", "approved"]
                    
                    logger.info(f"✅ Status verificado: {status} - Pago: {paid}")
                    
                    return {
                        "success": True,
                        "transaction_id": transaction_id,
                        "status": status,
                        "paid": paid,
                        "amount": data.get("amount"),
                        "paid_at": paid_at,
                        "raw_response": response_data
                    }
                else:
                    error_msg = f"API retornou success=false"
                    logger.error(f"❌ {error_msg}")
                    return {
                        "success": False,
                        "error": error_msg
                    }
            else:
                error_msg = f"Erro HTTP {response.status_code}"
                logger.error(f"❌ {error_msg}")
                
                return {
                    "success": False,
                    "error": error_msg,
                    "status_code": response.status_code
                }
        
        except requests.exceptions.RequestException as e:
            error_msg = f"Erro de requisição: {str(e)}"
            logger.error(f"❌ {error_msg}")
            return {
                "success": False,
                "error": error_msg
            }
        
        except Exception as e:
            error_msg = f"Erro inesperado: {str(e)}"
            logger.error(f"❌ {error_msg}")
            return {
                "success": False,
                "error": error_msg
            }
    
    def _generate_qrcode(self, pix_code: str) -> str:
        """
        Gera imagem QR Code a partir do código PIX copia e cola
        
        Args:
            pix_code: Código PIX copia e cola
        
        Returns:
            str: QR Code em base64 (data:image/png;base64,...)
        """
        try:
            import qrcode as qr_lib
            
            # Criar QR Code usando a função make diretamente
            img = qr_lib.make(pix_code)
            
            # Converter para base64
            buffer = io.BytesIO()
            img.save(buffer, format='PNG')
            buffer.seek(0)
            img_data = buffer.getvalue()
            img_base64 = base64.b64encode(img_data).decode()
            
            return f"data:image/png;base64,{img_base64}"
            
        except Exception as e:
            logger.error(f"❌ Erro ao gerar QR Code: {str(e)}")
            return ""


# Instância global do gateway
_gateway = None


def get_gateway() -> BlackCatPaymentsGateway:
    """Retorna instância do gateway (singleton)"""
    global _gateway
    if _gateway is None:
        _gateway = BlackCatPaymentsGateway()
    return _gateway


def create_blackcat_pix(
    customer_name: str,
    customer_email: str,
    customer_cpf: str,
    customer_phone: str,
    amount_cents: int,
    description: str
) -> dict:
    """
    Função auxiliar para criar PIX via BlackCat Pagamentos
    
    Args:
        customer_name: Nome do cliente
        customer_email: Email do cliente
        customer_cpf: CPF do cliente
        customer_phone: Telefone do cliente
        amount_cents: Valor em centavos (ex: 2490 para R$ 24.90)
        description: Descrição
    
    Returns:
        dict com resultado da criação
    """
    gateway = get_gateway()
    return gateway.create_pix(
        customer_name=customer_name,
        customer_email=customer_email,
        customer_cpf=customer_cpf,
        customer_phone=customer_phone,
        amount_cents=amount_cents,
        description=description
    )


def check_blackcat_status(transaction_id: str) -> dict:
    """
    Função auxiliar para verificar status de pagamento
    
    Args:
        transaction_id: ID da transação
    
    Returns:
        dict com status da transação
    """
    gateway = get_gateway()
    return gateway.check_status(transaction_id)
