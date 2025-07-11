from flask import Flask, request, render_template, redirect, url_for, jsonify, flash, session
# Importar LoginManager y current_user desde flask_login
from pymongo import MongoClient
from datetime import datetime
import os

import logging
from werkzeug.security import generate_password_hash, check_password_hash 
from werkzeug.utils import secure_filename
from bson import ObjectId
import locale

try:
    locale.setlocale(locale.LC_TIME, 'es_ES.UTF-8')   # 1. Intenta español (si está disponible)
except locale.Error:
    try:
        locale.setlocale(locale.LC_TIME, 'C.UTF-8')    # 2. Si no hay español, intenta C.UTF-8 (más común)
    except locale.Error:
        locale.setlocale(locale.LC_TIME, 'C')          # 3. Si todo falla, usa configuración mínima y segura


# Configuración del logging
logging.basicConfig(
    filename='app.log',
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
logging.getLogger().addHandler(console_handler)

# Conexión a la base de datos MongoDB
client = MongoClient('mongodb+srv://71524428:RZ1nwfbZvm8vLBgo@cluster0.d3ag9l2.mongodb.net/')

db = client['Coop']
coleccion = db['datos_ingresados']
usuarios_collection=db['datos_creados']
config_collection = db['config']  # Colección para la configuración



# Creación de la app Flask
app = Flask(__name__)
app.secret_key='Daniel08061'
# Inicializa el estado en la base de datos si no existe
def initialize_config():
    if config_collection.count_documents({}) == 0:
        config_collection.insert_one({'usuarios_registrados': False})

initialize_config()
@app.route('/registrar_usuario', methods=['GET', 'POST'])
def register():
    print("Se ha accedido a la ruta de registro.")
    if request.method == 'POST':
        username = request.form['username']
        nickname = request.form['nickname']
        password = request.form['password']

        # Verificar si el usuario ya existe
        if usuarios_collection.find_one({'username': username}):
            flash('Este nombre de usuario ya está registrado', 'danger')
            print("Mensaje flash: Este nombre de usuario ya está registrado")
        else:
            # Hashear la contraseña
            hashed_password = generate_password_hash(password, method='pbkdf2:sha256')

            # Asignar rol basado en el número de usuarios registrados
            role = 'ADMIN' if usuarios_collection.count_documents({}) == 0 else 'USER'
            
            # Insertar el nuevo usuario en la base de datos con el rol asignado
            usuarios_collection.insert_one({
                'username': username,
                'nickname': nickname,
                'password': hashed_password,
                'role': role
            })

            # Cambiar el estado de usuarios registrados a True
            config_collection.update_one({}, {'$set': {'usuarios_registrados': True}})

            flash('REGISTRO CREADO', 'success')
            print("Mensaje flash: REGISTRO CREADO")
            return redirect(url_for('login'))

    return render_template('registro.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    print("Se ha accedido a la ruta de inicio de sesión.")
    if request.method == 'POST':
        nickname = request.form['nickname']
        password = request.form['password']
        
        user = usuarios_collection.find_one({'nickname': nickname})
        if user and check_password_hash(user['password'], password):
            flash('Inicio de sesión exitoso', 'success')
            session['nickname'] = user['nickname']
            session['role'] = user.get('role', 'USER')  # Obtener el rol y establecer 'USER' como valor predeterminado
            return redirect(url_for('dashboard', nickname=user['nickname']))
        else:
            flash('Nickname o contraseña incorrectos', 'danger')

    config = config_collection.find_one({})
    usuarios_registrados = config['usuarios_registrados'] if config else False

    return render_template('login.html', usuarios_registrados=usuarios_registrados)





@app.route('/logout')
def logout():
    # Elimina la sesión del usuario
    session.pop('username', None)  # Elimina el nombre de usuario de la sesión
    flash('Has cerrado sesión exitosamente.', 'success')  # Mensaje de éxito
    return redirect(url_for('index'))  # Redirige a la página principal (ajusta el nombre de la ruta según sea necesario)

@app.route('/dashboard/<nickname>')
def dashboard(nickname):
    rol = session.get('rol')  # Obtener el rol del usuario de la sesión
    is_admin = rol == 'ADMIN'  # Determinar si el usuario es ADMIN
    return render_template('dashboard.html', nickname=nickname, is_admin=is_admin)


@app.route('/')
def index():
    # Verificar si hay usuarios registrados
    user_count = usuarios_collection.count_documents({})  # Contar usuarios en la base de datos
    usuarios_registrados = user_count > 0  # True si hay usuarios, False si no

    return render_template('login.html', usuarios_registrados=usuarios_registrados)


@app.route('/crear_usuario', methods=['GET', 'POST'])
def crear_usuario():
    if request.method == 'POST':
        # Obtener los datos del formulario
        id_user = request.form.get('id_user', '')
        dni = request.form.get('dni')

        # Verificar si ya existe el id_user o dni en la base de datos
        existing_user = db.coleccion.find_one({"$or": [{"id_user": id_user}, {"dni": dni}]})
        
        # Agregar conteo de intentos en la sesión
        if existing_user:
            # Incrementa el contador de intentos en la sesión
            session['attempts'] = session.get('attempts', 0) + 1
            
            if session['attempts'] >= 2:
                flash('Advertencia: El usuario con este ID o DNI ya existe. Por favor, intenta con otros datos.', 'warning')
                session['attempts'] = 0  # Reiniciar contador tras mostrar advertencia
            else:
                flash('El usuario con este ID o DNI ya existe. Por favor, intenta nuevamente.', 'danger')
                
            logging.warning(f'Intento de registro fallido: ID {id_user} o DNI {dni} ya existen.')
            return redirect(url_for('crear_usuario'))
        
        # Si no hay duplicados, proceder con el registro y reiniciar contador
        session['attempts'] = 0  # Reinicia el contador en un registro exitoso
        nombre = request.form.get('nombre', '')
        apellido = request.form.get('apellido', '')
        tipo_documento = request.form.get('tipo_documento', '')
        carnet_extranjeria = request.form.get('carnet_extranjeria') if tipo_documento == 'carnet_extranjeria' else None
        direccion = request.form.get('direccion', '')
        tipo_direccion = request.form.get('tipo_direccion', 'otro')
        other_address = request.form.get('other_address_owner', None) if tipo_direccion == 'otro' else None
        maps_url = request.form.get('maps_url', '')

        telefonos = request.form.getlist('telefono')
        tipos_telefono = request.form.getlist('tipo_telefono')
        telefonos_data = [{'telefono': t, 'tipo': tp} for t, tp in zip(telefonos, tipos_telefono)]
        
        celular = request.form.get('celular', '')
        tipo_celular = request.form.get('tipo_celular', '')
        other_phone = request.form.get('other_phone_owner', None) if tipo_celular == 'Otros' else None

        comentarios = request.form.get('comentarios', '')
        fotos = request.files.getlist('fotos[]')
        documento = request.files.get('documento')

        uploads_dir = 'formulario/static/uploads'
        if not os.path.exists(uploads_dir):
            os.makedirs(uploads_dir)

        foto_filenames = []
        for foto in fotos:
            if foto.filename:
                filepath = os.path.join(uploads_dir, foto.filename)
                foto.save(filepath)
                foto_filenames.append(foto.filename)

        documento_filename = None
        if documento and documento.filename:
            documento_filename = documento.filename
            documento.save(os.path.join(uploads_dir, documento.filename))

        hora_registro = datetime.now().strftime("%H:%M:%S")

        # Insertar en la base de datos
        try:
            db.coleccion.insert_one({
                "id_user": id_user,
                "nombre": nombre,
                "apellido": apellido,
                "tipo_documento": tipo_documento,
                "dni": dni,
                "carnet_extranjeria": carnet_extranjeria,
                "direccion": direccion,
                "tipo_direccion": tipo_direccion,
                "other_address": other_address,
                "maps_url": maps_url,
                "telefonos": telefonos_data,
                "celular": celular,
                "tipo_celular": tipo_celular,
                "other_phone": other_phone,
                "comentarios": comentarios,
                "fotos": foto_filenames,
                "documento": documento_filename,
                "hora_registro": hora_registro,
                "datos_ingresados": []  # Inicializar la lista de datos ingresados
            })
            flash('Socio creado exitosamente.', 'success')
            return redirect(url_for('crear_usuario'))  # Redirigir para evitar reenvío de formulario
        except Exception as e:
            logging.error(f"Error al guardar en la base de datos: {e}")
            flash("Error al guardar en la base de datos.", 'danger')
            return redirect(url_for('crear_usuario'))

    # Si es un GET, simplemente renderiza la página
    return render_template('index.html')

# Definir la carpeta de subida
UPLOAD_FOLDER = 'uploads/'
ALLOWED_EXTENSIONS = {'pdf', 'doc', 'docx', 'jpg', 'jpeg', 'png'}

# Función para verificar si el archivo es permitido
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
@app.route('/buscar_usuario', methods=['GET', 'POST'])
def buscar_usuario():
    resultados = []  # Vaciar resultados al hacer un GET
    query = {}  # Inicializar la consulta
    error = None  # Inicializar variable de error

    if request.method == 'POST':
        tipo_busqueda = request.form.get('tipo_busqueda')  # Capturar el tipo de búsqueda seleccionado
        valor_busqueda = request.form.get('valor_busqueda').strip()  # Capturar el valor ingresado por el usuario
        dni_busqueda = request.form.get('dni').strip()  # Capturar el DNI ingresado por el usuario

        # Construcción de la consulta
        if tipo_busqueda == 'id_user' and valor_busqueda:
            query['id_user'] = valor_busqueda
        elif tipo_busqueda == 'dni' and dni_busqueda:
            query['dni'] = dni_busqueda
        elif tipo_busqueda == 'nombre' and valor_busqueda:
            # Usar solo el nombre para buscar
            query['nombre'] = {"$regex": f".*{valor_busqueda}.*", "$options": "i"}
        elif tipo_busqueda == 'apellido' and valor_busqueda:
            # Usar solo el apellido para buscar
            query['apellido'] = {"$regex": f".*{valor_busqueda}.*", "$options": "i"}
        elif tipo_busqueda == 'nombre_completo' and valor_busqueda:
            partes_nombre = valor_busqueda.split()  # Divide el valor en nombre y apellido
            if len(partes_nombre) >= 2:  # Asegúrate de que haya nombre y apellido
                nombre = partes_nombre[0]
                apellido = " ".join(partes_nombre[1:])
                query = {
                    "$or": [
                        {"nombre": {"$regex": f".*{nombre}.*", "$options": "i"}},
                        {"apellido": {"$regex": f".*{apellido}.*", "$options": "i"}}
                    ]
                }
            else:
                # Si solo hay un valor, intenta buscar en nombre o apellido
                query = {
                    "$or": [
                        {"nombre": {"$regex": f".*{valor_busqueda}.*", "$options": "i"}},
                        {"apellido": {"$regex": f".*{valor_busqueda}.*", "$options": "i"}}
                    ]
                }

        # Imprimir la consulta para depuración
        print(f'Consulta: {query}')

        # Si la consulta tiene algún criterio, realiza la búsqueda
        if query:
            resultados = list(db.coleccion.find(query))
            print(f'Resultados: {resultados}')  # Imprimir resultados para depuración

            # Agregar datos de información adicional
            for resultado in resultados:
                resultado['direccion'] = resultado.get('direccion', 'No disponible')
                resultado['telefono'] = resultado.get('telefono', 'No disponible')
                resultado['celular'] = resultado.get('celular', 'No disponible')
                resultado['comentarios'] = resultado.get('comentarios', 'No disponible')
                resultado['fotos'] = resultado.get('fotos', [])
                resultado['documentos'] = resultado.get('documentos', [])

                # Recuperar datos ingresados adicionales
                datos_ingresados = db.coleccion.find_one({"id_user": resultado['id_user']}, {"datos_ingresados": 1})
                resultado['datos_ingresados'] = datos_ingresados['datos_ingresados'] if datos_ingresados else []

        if not resultados:
            error = 'No se encontraron resultados para la búsqueda.'

        # Registrar la búsqueda en la colección de logs
        log_entry = {
            "busqueda": {
                "tipo": tipo_busqueda,
                "valor": valor_busqueda or dni_busqueda,  # Registrar el valor correspondiente
                "fecha_hora": datetime.now()
            }
        }
        db.busquedas.insert_one(log_entry)
        logging.info(f'Búsqueda realizada: {log_entry}')

    else:
        # Manejar el caso GET, obteniendo los parámetros de la URL si están presentes
        nombre = request.args.get('nombre')
        dni = request.args.get('dni')
        id_user = request.args.get('id_user')  # Obtener id_user de la URL

        # Crear la consulta basada en los parámetros disponibles
        if nombre:
            query['nombre'] = {"$regex": nombre, "$options": "i"}  # Permitir buscar por nombre solo
        if dni:
            query['dni'] = dni
        if id_user:
            query['id_user'] = id_user  # Agregar a la consulta si está presente

        # Si la consulta tiene algún criterio, realiza la búsqueda
        if query:
            resultados = list(db.coleccion.find(query))

            # Agregar datos de información adicional
            for resultado in resultados:
                resultado['direccion'] = resultado.get('direccion', 'No disponible')
                resultado['telefono'] = resultado.get('telefono', 'No disponible')
                resultado['celular'] = resultado.get('celular', 'No disponible')
                resultado['comentarios'] = resultado.get('comentarios', 'No disponible')
                resultado['fotos'] = resultado.get('fotos', [])
                resultado['documentos'] = resultado.get('documentos', [])

                # Recuperar datos ingresados adicionales
                datos_ingresados = db.coleccion.find_one({"id_user": resultado['id_user']}, {"datos_ingresados": 1})
                resultado['datos_ingresados'] = datos_ingresados['datos_ingresados'] if datos_ingresados else []

    # Renderizar la página con los resultados
    return render_template('index2.html', resultados=resultados, error=error, uploads='/uploads')






@app.route('/ver_informacion/<id_user>')
def ver_informacion(id_user):
    try:
        usuario = db.coleccion.find_one({"id_user": id_user})  # Cambia 'coleccion' al nombre de tu colección
        if usuario:
            
            return render_template('index5.html', usuario=usuario)
        else:
            return "Usuario no encontrado", 404
    except Exception as e:
        logging.error(f"Error al buscar usuario: {e}")
        return str(e), 500  # Devuelve el error como respuesta
@app.route('/index8')
def index8():
    return render_template('index8.html')
@app.route('/modificar_usuario/<id_user>', methods=['GET', 'POST'])
def modificar_usuario(id_user):
    usuario = db.coleccion.find_one({"id_user": id_user})
    fecha_modificacion = None
    analista = session.get('nickname', 'Desconocido')

    if request.method == 'POST':
        nombre = request.form.get('nombre')
        apellido = request.form.get('apellido')
        tipo_documento = request.form.get('tipo_documento')
        dni = request.form.get('dni') if tipo_documento == 'dni' else None
        carnet_extranjeria = request.form.get('carnet_extranjeria') if tipo_documento == 'carnet_extranjeria' else None
        direccion = request.form.get('direccion')
        tipo_direccion = request.form.get('tipo_direccion')
        nuevos_telefonos = request.form.getlist('telefono')
        nuevos_tipos_telefono = request.form.getlist('tipo_telefono')
        telefonos_data = [{'telefono': t, 'tipo': tp} for t, tp in zip(nuevos_telefonos, nuevos_tipos_telefono)]
        celular = request.form.get('celular')
        comentarios = request.form.get('comentarios')
        maps_url = request.form.get('maps_url')
        other_address_owner = request.form.get('other_address')
        tipo_celular = request.form.get('tipo_celular')  # Nuevo campo para el tipo de celular
        other_phone_owner = request.form.get('other_phone')  # Nuevo campo para dueño del celular
        fecha_modificacion = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        cambios = []
        detalles_cambios = []

        # Verificación de cambios
        if usuario['nombre'] != nombre:
            cambios.append('nombre')
            detalles_cambios.append({'anterior': usuario['nombre'], 'nuevo': nombre})
        if usuario['apellido'] != apellido:
            cambios.append('apellido')
            detalles_cambios.append({'anterior': usuario['apellido'], 'nuevo': apellido})
        if usuario['tipo_documento'] != tipo_documento:
            cambios.append('tipo_documento')
            detalles_cambios.append({'anterior': usuario['tipo_documento'], 'nuevo': tipo_documento})
        if usuario['dni'] != dni:
            cambios.append('dni')
            detalles_cambios.append({'anterior': usuario['dni'], 'nuevo': dni})
        if usuario['direccion'] != direccion:
            cambios.append('direccion')
            detalles_cambios.append({'anterior': usuario['direccion'], 'nuevo': direccion})
        if usuario['tipo_direccion'] != tipo_direccion:
            cambios.append('tipo_direccion')
            detalles_cambios.append({'anterior': usuario['tipo_direccion'], 'nuevo': tipo_direccion})
        if usuario['telefonos'] != telefonos_data:
            cambios.append('telefonos')
            detalles_cambios.append({'anterior': usuario['telefonos'], 'nuevo': telefonos_data})
        if usuario['celular'] != celular:
            cambios.append('celular')
            detalles_cambios.append({'anterior': usuario['celular'], 'nuevo': celular})
        if usuario['comentarios'] != comentarios:
            cambios.append('comentarios')
            detalles_cambios.append({'anterior': usuario['comentarios'], 'nuevo': comentarios})
        if usuario['maps_url'] != maps_url:
            cambios.append('maps_url')
            detalles_cambios.append({'anterior': usuario['maps_url'], 'nuevo': maps_url})
        if usuario.get('other_address_owner', '') != other_address_owner:
            cambios.append('other_address_owner')
            detalles_cambios.append({'anterior': usuario.get('other_address_owner', ''), 'nuevo': other_address_owner})
        if usuario.get('tipo_celular', '') != tipo_celular:
            cambios.append('tipo_celular')
            detalles_cambios.append({'anterior': usuario.get('tipo_celular', ''), 'nuevo': tipo_celular})
        if usuario.get('other_phone_owner', '') != other_phone_owner:
            cambios.append('other_phone_owner')
            detalles_cambios.append({'anterior': usuario.get('other_phone_owner', ''), 'nuevo': other_phone_owner})

        if cambios:
            cambio_info = {
                "analista": analista,
                "fecha_modificacion": fecha_modificacion,
                "detalles_cambios": detalles_cambios
            }

            db.coleccion.update_one({"id_user": id_user}, {
                "$set": {
                    "nombre": nombre,
                    "apellido": apellido,
                    "tipo_documento": tipo_documento,
                    "dni": dni,
                    "carnet_extranjeria": carnet_extranjeria,
                    "direccion": direccion,
                    "tipo_direccion": tipo_direccion,
                    "telefonos": telefonos_data,
                    "celular": celular,
                    "comentarios": comentarios,
                    "maps_url": maps_url,
                    "other_address_owner": other_address_owner,
                    "tipo_celular": tipo_celular,  # Almacenar el tipo de celular
                    "other_phone_owner": other_phone_owner,  # Almacenar el dueño del celular
                },
                "$push": {
                    "datos_modificados": cambio_info
                }
            })
            flash("Los datos han sido modificados correctamente.", "success")

        return redirect(url_for('modificar_usuario', id_user=id_user))

    return render_template('index4.html', usuario=usuario, analista=analista, fecha_modificacion=fecha_modificacion)

@app.route('/agregar_informacion/<id_user>', methods=['GET', 'POST'])
def agregar_informacion(id_user):
    usuario = db.coleccion.find_one({"id_user": id_user})
    if usuario is None:
        mensaje = "Usuario no encontrado."
        return render_template('index3.html', mensaje=mensaje)

    mensaje = ""
    analista = session.get('nickname', 'Desconocido')

    # Recuperar el historial de datos ingresados
    historial = usuario.get("datos_ingresados", [])

    if request.method == 'POST':
        try:
            # Captura los datos del formulario
            nueva_info = {
                "comentarios": request.form.get('comentarios', '').strip(),
                "direccion": request.form.get('direccion', '').strip(),
                "direccionTipo": request.form.get('direccionTipo', '').strip(),
                "telefono": request.form.get('telefono', '').strip(),
                "telefonoTipo": request.form.get('telefonoTipo', '').strip(),
                "fecha_agregado": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "agregado_por": analista,
                "maps_url": request.form.get('maps_url', '').strip(),
                "nombrePropietarioDireccion": request.form.get('nombrePropietarioDireccion', '').strip(),
                "nombrePropietarioTelefono": request.form.get('nombrePropietarioTelefono', '').strip()
            }

            # Verificar si al menos uno de los campos está lleno
            if any(nueva_info.values()):
                # Obtener el número de entradas ya existentes
                datos_ingresados_arr = usuario.get("datos_ingresados", [])
                id_new = str(len(datos_ingresados_arr) + 1)

                # Agregar la nueva información al historial
                db.coleccion.update_one(
                    {"id_user": id_user},
                    {
                        "$push": {
                            "datos_ingresados": {
                                "id": id_new,
                                **{k: v for k, v in nueva_info.items() if v}  # Solo agregar campos que no están vacíos
                            }
                        }
                    }
                )

                mensaje = "Información adicional agregada exitosamente."
                logging.info(f'Información adicional agregada para el usuario: {id_user}')

            else:
                mensaje = "No se ha ingresado información válida."

            # Redirige a la misma página después de agregar la información
            return redirect(url_for('agregar_informacion', id_user=id_user))

        except Exception as e:
            logging.error(f'Error al agregar información: {e}')
            mensaje = "Error al agregar información."

    return render_template('index3.html', usuario=usuario, id_user=id_user, mensaje=mensaje, analista=analista, historial=historial)




from flask import jsonify

@app.route('/actualizar_informacion/<id_user>/<dato_id>', methods=['POST'])
def actualizar_informacion(id_user, dato_id):
    # Obtener los datos del formulario
    comentarios = request.form.get('comentarios', '').strip()
    direccion_tipo = request.form.get('direccion_tipo', '').strip()
    otra_direccion = request.form.get('otra_direccion', '').strip()
    direccion = request.form.get('direccion', '').strip()
    telefono_tipo = request.form.get('telefono_tipo', '').strip()
    otro_telefono = request.form.get('otro_telefono', '').strip()
    telefono = request.form.get('telefono', '').strip()
    url_maps = request.form.get('url_maps', '').strip()

    # Verificar que el dato existe en la base de datos
    dato = db.coleccion.find_one({"_id": ObjectId(dato_id), "id_user": id_user})

    if not dato:
        flash("El dato que intentas actualizar no existe.")
        return redirect(url_for('ver_usuario', id_user=id_user))

    # Actualizar el dato en la base de datos
    try:
        db.coleccion.update_one(
            {"_id": ObjectId(dato_id), "id_user": id_user},
            {
                "$set": {
                    "comentarios": comentarios,
                    "direccion_tipo": direccion_tipo,
                    "otra_direccion": otra_direccion,
                    "direccion": direccion,
                    "telefono_tipo": telefono_tipo,
                    "otro_telefono": otro_telefono,
                    "telefono": telefono,
                    "url_maps": url_maps,
                    "ultima_modificacion": datetime.now()  # Guardar la fecha de la última modificación
                }
            }
        )
        flash("La información se actualizó correctamente.")
    except Exception as e:
        logging.error(f"Error al actualizar los datos: {e}")
        flash("Hubo un error al actualizar la información.")

    return redirect(url_for('ver_informacion', id_user=id_user))


from flask import jsonify, render_template, session,request
@app.route('/informacion_usuario/<id_user>', methods=['GET', 'POST']) 
def informacion_usuario(id_user):
    if request.method == 'POST':
        # Obtener el ID del dato que se está editando
        dato_id = request.form.get('dato_id')

        # Obtener los nuevos valores del formulario
        nuevo_comentario = request.form.get('comentarios')
        nueva_direccion = request.form.get('direccion')
        nuevo_nombre_propietario_direccion = request.form.get('nombrePropietarioDireccion')
        nuevo_telefono = request.form.get('telefono')
        nuevo_nombre_propietario_telefono = request.form.get('nombrePropietarioTelefono')
        nuevo_maps_url = request.form.get('maps_url')

        analista = session.get('nickname', 'Desconocido')

        # Obtener la fecha y hora actual
        fecha_modificacion = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        modificacion = {
            "analista": analista,
            "fecha_modificacion": fecha_modificacion,
            "nuevo_comentario": nuevo_comentario
        }

        try:
            # Actualizar los campos en "datos_ingresados" usando el dato_id
            result = db.coleccion.update_one(
                {"id_user": id_user, "datos_ingresados.id": dato_id},
                {
                    "$set": {
                        "datos_ingresados.$.comentarios": nuevo_comentario,
                        "datos_ingresados.$.direccion": nueva_direccion,
                        "datos_ingresados.$.nombrePropietarioDireccion": nuevo_nombre_propietario_direccion,
                        "datos_ingresados.$.telefono": nuevo_telefono,
                        "datos_ingresados.$.nombrePropietarioTelefono": nuevo_nombre_propietario_telefono,
                        "datos_ingresados.$.maps_url": nuevo_maps_url
                    }
                }
            )

            if result.matched_count == 0:
                return jsonify({"success": False, "message": "No se encontró el usuario o el dato a modificar."}), 404

            return jsonify({"success": True, "message": "Datos actualizados exitosamente."}), 200
        
        except Exception as e:
            return jsonify({"success": False, "message": f"Error en el servidor: {str(e)}"}), 500

    usuario = db.coleccion.find_one({"id_user": id_user})
    if not usuario:
        return "Usuario no encontrado.", 404

    return render_template('index5.html', usuario=usuario)

    
@app.route('/historial_llamadas')
def historial_llamadas():
    return render_template('historial_llamadas.html')
@app.route('/registrar_llamadas/')
def registrar_llamadas():
    usuario_id = request.args.get('id')
    nombre = request.args.get('nombre')
    apellido = request.args.get('apellido')
    dni = request.args.get('dni')

    # Buscar el usuario en la base de datos
    usuario = db.coleccion.find_one({"id_user": usuario_id})

    # Inicializa los teléfonos
    telefonos = []

    if usuario:
        # Agrega los teléfonos del usuario
        for telefono in usuario.get('telefonos', []):
            telefonos.append({
                'tipo': telefono['tipo'],
                'numero': telefono['telefono']
            })
        
        # Agrega el número de celular del usuario
        if 'celular' in usuario:
            telefonos.append({
                'tipo': 'Celular',  # Puedes personalizar el tipo como desees
                'numero': usuario['celular']
            })

        # Agrega teléfonos adicionales de datos_ingresados
        if 'datos_ingresados' in usuario:
            for dato in usuario['datos_ingresados']:
                telefonos.append({
                    'tipo': dato.get('telefonoTipo', 'Otro'),
                    'numero': dato['telefono']
                })

    return render_template(
        'index8.html', 
        usuario_id=usuario_id, 
        nombre=nombre, 
        apellido=apellido, 
        dni=dni, 
        telefonos=telefonos  # Pasa los teléfonos al template
    )
@app.route('/api/llamadas', methods=['POST'])
def registrar_llamada():


    data = request.json
    
    usuario_id = data.get('usuario_id')
    contesto = data.get('contesto')
    comentario = data.get('comentario')
    compromiso = data.get('compromiso')
    numero = data.get('numero')

    # Validar campos obligatorios
    if not usuario_id or contesto is None or not numero:
        return jsonify({"error": "Faltan datos obligatorios"}), 400

    # Validar que el campo contesto sea 'Sí' o 'No'
    if contesto not in ["Sí", "No"]:
        return jsonify({"error": "El campo 'contesto' debe ser 'Sí' o 'No'."}), 400

    # Verificar si contesto es 'Sí' y manejar el compromiso
    compromiso_dt = None
    if contesto == "Sí":
        # Si no se proporciona compromiso, no se devuelve un error
        if compromiso:
            try:
                compromiso_dt = datetime.strptime(compromiso, '%Y-%m-%dT%H:%M')
            except ValueError:
                return jsonify({"error": "Formato de fecha y hora de compromiso no válido. Use 'YYYY-MM-DDTHH:MM'."}), 400

    # Validar que el comentario no esté vacío
    if not comentario.strip():
        return jsonify({"error": "El campo de comentario no puede estar vacío."}), 400

    # Obtener la fecha y hora actuales
    fecha_actual = datetime.now()

    # Usar un diccionario para obtener el día de la semana en español
    dias_semana = {
        0: "lunes",
        1: "martes",
        2: "miércoles",
        3: "jueves",
        4: "viernes",
        5: "sábado",
        6: "domingo"
    }
    dia = dias_semana[fecha_actual.weekday()]  # Obtener el nombre del día en español
    hora = fecha_actual.strftime('%H:%M:%S')  # Obtener la hora en formato HH:MM:SS

    # Crear el registro de la llamada
    nueva_llamada = {
        "usuario_id": usuario_id,
        "dia": dia,
        "hora": hora,
        "contesto": contesto,
        "comentario": comentario,
        "compromiso": compromiso_dt,  # Puede ser None si no se proporcionó
        "numero": numero
    }

    # Insertar el registro en la base de datos
    try:
        db.llamadas.insert_one(nueva_llamada)  # Asegúrate de que 'llamadas' es la colección correcta
        return jsonify({"mensaje": "Llamada registrada exitosamente"}), 201
    except Exception as e:
        return jsonify({"error": f"Error al registrar la llamada: {str(e)}"}), 500



from datetime import datetime
@app.route('/api/llamadas/buscar', methods=['GET'])
def obtener_llamadas():
    usuario_id = request.args.get('usuario_id')
    # Validar el usuario_id para asegurarse de que es un valor adecuado
    if not usuario_id or not usuario_id.isnumeric():
        return jsonify({"error": "ID de usuario no válido."}), 400
    
    fecha_actual = datetime.now()
    dia_actual = fecha_actual.strftime('%A')

    try:
        # Consulta en la base de datos
        llamadas_cursor = db.llamadas.find({"usuario_id": usuario_id, "dia": dia_actual})

        # Convertir el cursor a una lista de llamadas
        llamadas_lista = []
        for llamada in llamadas_cursor:
            llamada_info = {
                "usuario_id": llamada["usuario_id"],
                "dia": llamada["dia"],
                "hora": llamada.get("hora"),
                "numero": llamada.get("numero"),
                "contesto": "Sí" if llamada.get("contesto") else "No",
                "comentario": llamada.get("comentario", ""),
                "compromiso": llamada["compromiso"].strftime('%Y-%m-%dT%H:%M') if llamada.get("compromiso") else None
            }
            llamadas_lista.append(llamada_info)

        # Retornar 404 si no se encuentran llamadas
        if not llamadas_lista:
            return jsonify({"error": "No se encontraron llamadas para el usuario en el día actual."}), 404

        return jsonify(llamadas_lista), 200
    
    except Exception as e:
        # Manejo de errores
        return jsonify({"error": f"Hubo un error al cargar las llamadas: {str(e)}"}), 500




from datetime import datetime
@app.route('/api/llamadas/buscar', methods=['GET'])
def buscar_llamadas():
    # Obtener el ID de usuario desde los parámetros de la solicitud
    usuario_id = request.args.get('usuario_id')
    
    # Verificar si el ID se está capturando correctamente
    print(f"ID de Usuario recibido: {usuario_id}")
    
    # Si no se proporciona el ID, retornar un error
    if not usuario_id:
        return jsonify({"error": "El ID de usuario es requerido."}), 400

    # Convertir usuario_id a entero si es necesario
    try:
        usuario_id = int(usuario_id)
    except ValueError:
        return jsonify({"error": "El ID de usuario debe ser un número."}), 400  # Retorna error si la conversión falla

    # Buscar llamadas en la base de datos usando usuario_id
    try:
        llamadas = list(db.llamadas.find({"usuario_id": str(usuario_id)}))  # Asegúrate de que usuario_id en la DB sea string
    except Exception as e:
        print(f"Error al buscar en la base de datos: {e}")
        return jsonify({"error": "Error interno en el servidor."}), 500  # Error interno del servidor

    # Depurar el resultado de la búsqueda
    print(f"Llamadas encontradas: {llamadas}")

    # Si no se encuentran llamadas, retornar una lista vacía
    if not llamadas:
        print("No se encontraron llamadas para el ID proporcionado.")
        return jsonify([])  # Retorna vacío si no hay llamadas

    # Preparar los datos para la respuesta
    result = []
    for llamada in llamadas:
        # Formato de día
        dia = llamada['fecha'].strftime('%d/%m/%Y') if isinstance(llamada.get('fecha'), datetime) else 'N/A'
        
        # Formato de compromiso
        if 'compromiso' in llamada:
            if isinstance(llamada['compromiso'], datetime):
                compromiso = llamada['compromiso'].strftime('%d/%m/%Y %H:%M:%S')
            else:
                compromiso = llamada['compromiso']  # Ya es una cadena, así que simplemente la usamos
        else:
            compromiso = 'N/A'
        
        # Crear el diccionario con los datos de la llamada
        result.append({
            'usuario_id': llamada.get('usuario_id', 'N/A'),
            'dia': dia,
            'hora': llamada.get('hora', 'N/A'),  # Usar N/A si no hay hora
            'numero': llamada.get('numero', 'N/A'),  # Usar N/A si no hay número
            'contesto': 'Sí' if llamada.get('contesto') else 'No',  # Manejar 'contesto' como Sí o No
            'comentario': llamada.get('comentario', 'N/A'),  # Usar N/A si no hay comentario
            'compromiso': compromiso  # Si no existe 'compromiso', se asigna 'N/A'
        })
    
    return jsonify(result)

from datetime import datetime
import locale

# Configurar la localización a español

@app.route('/ver_llamadas')
def ver_llamadas():
    # Obtener todas las llamadas de la base de datos
    llamadas = list(db.llamadas.find())

    # Diccionario para traducir días de la semana al español
    dias_en_espanol = {
        0: 'Lunes',
        1: 'Martes',
        2: 'Miércoles',
        3: 'Jueves',
        4: 'Viernes',
        5: 'Sábado',
        6: 'Domingo'
    }

    # Formatear la fecha para cada llamada
    for llamada in llamadas:
        fecha_llamada = llamada.get('fecha')  # Debe ser un objeto datetime o un string en formato conocido

        if isinstance(fecha_llamada, str):
            try:
                fecha_llamada = datetime.strptime(fecha_llamada, '%Y-%m-%d %H:%M:%S')
            except ValueError:
                try:
                    fecha_llamada = datetime.strptime(fecha_llamada, '%Y-%m-%d')
                except ValueError:
                    print(f"Error al convertir la fecha: {fecha_llamada}")
                    continue  # Saltar si no se puede convertir

        # Si no es `datetime` y no se pudo convertir, continuar al siguiente
        if not isinstance(fecha_llamada, datetime):
            continue

        # Obtener el día de la semana en español y la hora
        dia_semana = fecha_llamada.weekday()
        llamada['dia'] = dias_en_espanol[dia_semana]
        llamada['hora'] = fecha_llamada.strftime('%H:%M:%S')
        llamada['fecha_formateada'] = fecha_llamada.strftime('%d de %B de %Y')  # Fecha completa en español

    # Renderiza la plantilla con las llamadas
    return render_template('index7.html', llamadas=llamadas)
@app.route('/buscar_numero', methods=['GET', 'POST'])
def buscar_numero():
    resultados = []
    error = None

    if request.method == 'POST':
        tipo_busqueda = request.form.get('tipo_busqueda')
        valor_busqueda = request.form.get('valor_busqueda', '').strip()
        dni = request.form.get('dni', '').strip()

        # Validación de campos de búsqueda
        if tipo_busqueda not in ['id_user', 'dni', 'nombre_completo']:
            error = 'Tipo de búsqueda no válido.'
        elif tipo_busqueda == 'dni' and not dni.isdigit():
            error = 'El DNI debe ser un número válido.'

        if not error:
            if tipo_busqueda == 'id_user':
                usuario = db.coleccion.find_one({"id_user": valor_busqueda})
                if usuario:
                    resultados.append(usuario)
                else:
                    error = 'No se encontró ningún usuario con ese ID.'

            elif tipo_busqueda == 'dni':
                usuario = db.coleccion.find_one({"dni": dni})
                if usuario:
                    resultados.append(usuario)
                else:
                    error = 'No se encontró ningún usuario con ese DNI.'

            elif tipo_busqueda == 'nombre_completo':
                partes_nombre = valor_busqueda.split()
                if len(partes_nombre) > 1:
                    nombre = partes_nombre[0]
                    apellido = " ".join(partes_nombre[1:])
                    resultados = list(db.coleccion.find({
                        "nombre": {'$regex': nombre, '$options': 'i'},
                        "apellido": {'$regex': apellido, '$options': 'i'}
                    }))
                else:
                    resultados = list(db.coleccion.find({
                        '$or': [
                            {"nombre": {'$regex': valor_busqueda, '$options': 'i'}},
                            {"apellido": {'$regex': valor_busqueda, '$options': 'i'}}
                        ]
                    }))

                if not resultados:
                    error = 'No se encontraron usuarios con ese nombre o apellido.'

        for resultado in resultados:
            resultado['nombre'] = resultado.get('nombre', 'No disponible')
            resultado['apellido'] = resultado.get('apellido', 'No disponible')
            resultado['dni'] = resultado.get('dni', 'No disponible')
            resultado['telefonos'] = resultado.get('telefonos', [{'tipo': 'No disponible', 'telefono': 'No disponible'}])
            resultado['celular'] = resultado.get('celular', 'No disponible')

            datos_ingresados = db.coleccion.find_one({"id_user": resultado['id_user']}, {"datos_ingresados": 1})
            if datos_ingresados and 'datos_ingresados' in datos_ingresados:
                resultado['datos_ingresados'] = datos_ingresados['datos_ingresados']
                
                for dato in resultado['datos_ingresados']:
                    if 'telefono' in dato:
                        nuevo_telefono = {
                            'tipo': dato.get('telefonoTipo', 'Otro'),
                            'telefono': dato['telefono']
                        }
                        resultado['telefonos'].append(nuevo_telefono)

    return render_template('index9.html', resultados=resultados, error=error)




if __name__ == "__main__":
    app.run(host='0.0.0.0', port=80)