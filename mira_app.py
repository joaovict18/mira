from pypdf import PdfReader
import re
import tkinter as tk
from tkinter import filedialog, ttk, scrolledtext
import pandas as pd
import io
import os

LIMIAR_JACCARD = 0.015
CAMINHO_PDF = 'meu_artigo.pdf' 
CAMINHO_CSV = 'base_artigos_unificados.csv'

# CLASSE 1: TextExtractor (Processa o PDF e extrai as Keywords)

class TextExtractor:
    # Extrai texto e palavras-chave de um único arquivo PDF.

    KEYWORDS_INDICATORS = ['palavras-chave', 'keywords', 'palavras chave', 'palavras chaves']

    def __init__(self, path):
        self.path = path
        self.pdf_reader = None
        self.page_content = ''

        try:
            self.pdf_reader = PdfReader(path)
            self.page_content = self._extract_content() 
        except FileNotFoundError:
            raise FileNotFoundError(f"Erro: Arquivo PDF não encontrado em {path}")
        except Exception as e:
            raise Exception(f"Erro ao processar PDF: {e}")

    def _extract_content(self):
        if self.pdf_reader is None:
            return '' 
            
        full_text = ''
        for pdf_page in self.pdf_reader.pages:
            try:
                full_text += pdf_page.extract_text().lower() 
            except:
                continue
        return full_text

    def _find_keywords_indicator(self):
        for indicator in self.KEYWORDS_INDICATORS:
            if indicator in self.page_content:
                return indicator
        return None
    
    def get_keywords(self):
        indicator = self._find_keywords_indicator()
        if not indicator:
            return []
        return self._extract_keywords(indicator)

    def _extract_keywords(self, indicator):
        
        # Encontra o ponto de início após o indicador
        start_index = self.page_content.index(indicator) + len(indicator)
        text_after_indicator = self.page_content[start_index:].strip()

        # Padrão RegEx para delimitar a seção de palavras-chave (procura pelo início de outra seção)
        # O \s{2,} ajuda a capturar quebras de linha/espaços duplos que separam seções no PDF
        termination_pattern = r'resumo|abstract|1\.\s+(introdução|introduction|o\s+problema)|introdução|introduction|método|metodologia|\s{2,}'
        match = re.search(termination_pattern, text_after_indicator)

        if match:
            # Pega o texto da keyword até o início da próxima seção
            keywords_section = text_after_indicator[:match.start()]
        else:
            # Se não encontrar delimitador, pega os primeiros 200 caracteres por segurança
            keywords_section = text_after_indicator[:200]

        # Limpeza e Tokenização
        # Remove caracteres de pontuação comuns usados em listas de keywords
        keywords_section = re.sub(r'[:;,—()\-."]', ' ', keywords_section) 
        
        # Remove números (para evitar que "1." ou datas virem keywords)
        keywords_section = re.sub(r'\d+', '', keywords_section)
        
        raw_keywords = keywords_section.split()
        
        # Filtra palavras curtas e retorna a lista
        keywords = [word for word in raw_keywords if len(word) > 2]
        return keywords


# --- FUNÇÃO AUXILIAR PARA TOKENIZAÇÃO ---
def _clean_and_tokenize(text):
    """Limpa o texto, tokeniza, converte para set e filtra palavras curtas."""
    if not isinstance(text, str):
        text = str(text)
        
    cleaned_text = re.sub(r'[^\w\s]', '', text.lower()) # Remove pontuação, mantém letras e espaços
    raw_words = cleaned_text.split()
    
    # Retorna o SET de palavras para cálculo Jaccard
    return set(word for word in raw_words if len(word) > 2)


## CLASSE 2: CSVProcessor (Processa a Base de Dados Unificada)

class CSVProcessor:
    # Lê um CSV de artigos, armazena cada artigo individualmente e prepara o vocabulário para comparação.
    
    def __init__(self, path, title_column='titulo', content_column='conteudo'):
        self.path = path
        self.articles_data = [] 
        self.title_column = title_column
        self.content_column = content_column
        
        try:
            self._process_csv()
        except FileNotFoundError:
            raise FileNotFoundError(f"Erro: Arquivo CSV não encontrado em {self.path}")
        except KeyError:
            raise Exception(f"Erro: O CSV deve conter as colunas '{title_column}' e '{content_column}'.")
        except Exception as e:
            raise Exception(f"Erro ao processar CSV: {e}")

    def _process_csv(self):
        # Lê o CSV e processa o conteúdo de cada artigo individualmente.
        df = pd.read_csv(self.path)
        
        # Iterar sobre as linhas do DataFrame
        for index, row in df.iterrows():
            # Tenta pegar o título, se falhar, usa um nome padrão
            title = row.get(self.title_column, f"Artigo {index+1}") 
            content_set = _clean_and_tokenize(row[self.content_column])
            
            if content_set:
                self.articles_data.append({
                    'titulo': title,
                    'conteudo_set': content_set # Set de palavras do artigo para Jaccard
                })
                
    def get_article_comparison(self, keywords_set, limiar_jaccard):
        """
        Calcula o Índice de Jaccard entre as keywords do PDF e cada artigo do CSV.
        Retorna uma lista dos artigos que ultrapassam o limiar.
        """
        results = []
        
        if not self.articles_data:
            return results

        # Fórmula de Jaccard: J(A, B) = |A ∩ B| / |A ∪ B|
        
        for article in self.articles_data:
            set_artigo = article['conteudo_set']
            
            intersecao = len(keywords_set.intersection(set_artigo)) 
            uniao = len(keywords_set.union(set_artigo))
            
            jaccard_coefficient = round(intersecao / uniao, 4) if uniao > 0 else 0.0
            
            if jaccard_coefficient >= limiar_jaccard:
                results.append({
                    'titulo': article['titulo'],
                    'jaccard': jaccard_coefficient,
                    'intersecao': intersecao,
                    'uniao': uniao
                })

        # Ordenar os resultados pelo maior Jaccard
        results.sort(key=lambda x: x['jaccard'], reverse=True)
        return results


## CLASSE 3: App (Interface Gráfica Tkinter)

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Mira - Mapeamento Inteligente de Referências Acadêmicas")
        self.geometry("800x650")
        self.configure(bg="#f0f0f0")

        # Variáveis de Controle para os Inputs (Preenchidas com caminhos padrões)
        self.path_artigo1 = tk.StringVar(value=CAMINHO_PDF)
        self.path_artigo2 = tk.StringVar(value=CAMINHO_CSV)

        self._setup_ui()

    def _setup_ui(self):
        # Configuração de estilos
        style = ttk.Style()
        style.configure('TButton', font=('Arial', 10, 'bold'), padding=6)
        style.configure('TFrame', background='#f0f0f0')

        # Frame principal para Inputs
        input_frame = ttk.Frame(self, padding="10", style='TFrame')
        input_frame.pack(pady=10, padx=10, fill='x')

        # Input Artigo 1 (PDF)
        ttk.Label(input_frame, text="Arquivo 1 (PDF - Fonte de Keywords):", font=('Arial', 10, 'bold')).grid(row=0, column=0, padx=5, pady=5, sticky='w')
        ttk.Entry(input_frame, textvariable=self.path_artigo1, width=60).grid(row=0, column=1, padx=5, pady=5)
        ttk.Button(input_frame, text="Buscar PDF", command=lambda: self._browse_file(self.path_artigo1, [("Arquivos PDF", "*.pdf")])).grid(row=0, column=2, padx=5, pady=5)

        # Input Artigo 2 (CSV)
        ttk.Label(input_frame, text="Arquivo 2 (CSV - Base de Comparação):", font=('Arial', 10, 'bold')).grid(row=1, column=0, padx=5, pady=5, sticky='w')
        ttk.Entry(input_frame, textvariable=self.path_artigo2, width=60).grid(row=1, column=1, padx=5, pady=5)
        ttk.Button(input_frame, text="Buscar CSV", command=lambda: self._browse_file(self.path_artigo2, [("Arquivos CSV", "*.csv")])).grid(row=1, column=2, padx=5, pady=5)

        # Botão de Análise
        ttk.Button(self, text="▶️ Analisar Similaridade", command=self._analyze, style='TButton', cursor="hand2").pack(pady=10)

        # Área de Output
        ttk.Label(self, text="Resultados da Análise:", font=('Arial', 12, 'bold')).pack(pady=5)
        self.output_text = scrolledtext.ScrolledText(self, wrap=tk.WORD, width=90, height=20, font=('Consolas', 9))
        self.output_text.pack(pady=10, padx=10, fill='both', expand=True)
        self.output_text.tag_configure('header', foreground='navy', font=('Arial', 10, 'bold'))
        self.output_text.tag_configure('success', foreground='green', font=('Arial', 10, 'bold'))
        self.output_text.tag_configure('fail', foreground='red', font=('Arial', 10, 'bold'))

    def _browse_file(self, path_var, filetypes):
        # Abre a caixa de diálogo para seleção de arquivos (PDF ou CSV).
        filename = filedialog.askopenfilename(
            defaultextension=filetypes[0][1].strip('*'),
            filetypes=filetypes
        )
        if filename:
            path_var.set(filename)

    def _analyze(self):
        # Executa a análise de similaridade completa.
        path1 = self.path_artigo1.get()
        path2 = self.path_artigo2.get()
        
        self.output_text.delete(1.0, tk.END)

        if not path1 or not path2:
            self.output_text.insert(tk.END, "❌ Erro: Por favor, selecione ambos os arquivos (PDF e CSV).\n", 'fail')
            return

        try:
            # 1. Processar Artigo 1 (PDF) - Fonte de Keywords
            self.output_text.insert(tk.END, f"Processando Artigo 1 (PDF): {path1}\n", 'header')
            artigo_1 = TextExtractor(path1)
            keywords_artigo_1 = artigo_1.get_keywords()
            
            if not keywords_artigo_1:
                self.output_text.insert(tk.END, "⚠️ Aviso: Não foram encontradas Palavras-Chave no Artigo 1.\n", 'fail')
                return

            # Cria o set de keywords do PDF
            set_keywords_1 = set(keywords_artigo_1)
            self.output_text.insert(tk.END, f"Keywords (Artigo 1): {set_keywords_1}\n")
            self.output_text.insert(tk.END, "---" * 30 + "\n")

            # Processar Base de Artigos (CSV)
            self.output_text.insert(tk.END, f"Processando Base de Artigos (CSV): {path2}\n", 'header')
            
            # Instancia o processador CSV
            base_comparacao = CSVProcessor(path2)
            
            if not base_comparacao.articles_data:
                self.output_text.insert(tk.END, "❌ Erro: Não foi possível extrair artigos válidos do CSV. Verifique as colunas 'titulo' e 'conteudo'.\n", 'fail')
                return
            
            # CÁLCULO DE SIMILARIDADE INDIVIDUAL
            
            # Novo método que retorna APENAS os artigos similares
            resultados_similares = base_comparacao.get_article_comparison(set_keywords_1, LIMIAR_JACCARD)
            
            # Output Final
            
            self.output_text.insert(tk.END, "\n--- RESULTADOS DA SIMILARIDADE INDIVIDUAL (Jaccard) ---\n", 'header')
            self.output_text.insert(tk.END, f"Limiar de Similaridade (Jaccard): **{LIMIAR_JACCARD}**\n")
            self.output_text.insert(tk.END, f"Total de Artigos Processados na Base: {len(base_comparacao.articles_data)}\n\n")

            if resultados_similares:
                self.output_text.insert(tk.END, f"✅ Foram encontrados **{len(resultados_similares)}** Artigos com Similaridade (Jaccard >= {LIMIAR_JACCARD}):\n\n", 'success')
                
                # Exibir a lista de artigos similares
                for i, result in enumerate(resultados_similares):
                    self.output_text.insert(tk.END, f"  {i+1}. **{result['titulo']}**\n", 'header')
                    self.output_text.insert(tk.END, f"     Índice Jaccard: {result['jaccard']}\n")
                    self.output_text.insert(tk.END, f"     Intersecção (Palavras Comuns): {result['intersecao']}\n")
                    self.output_text.insert(tk.END, f"     União (Vocabulário Total): {result['uniao']}\n")
                    self.output_text.insert(tk.END, "     ---\n")
            else:
                self.output_text.insert(tk.END, f"❌ Nenhum Artigo atingiu o Limiar de Similaridade (Jaccard < {LIMIAR_JACCARD}).\n", 'fail')

        except Exception as e:
            # Imprime o erro no console para debug, mas mostra na GUI
            print(f"Erro completo: {e}")
            self.output_text.insert(tk.END, f"\n❌ Ocorreu um erro inesperado: {e}\n", 'fail')


if __name__ == "__main__":
    app = App()
    app.mainloop()
    